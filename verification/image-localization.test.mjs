import test from "node:test"
import assert from "node:assert/strict"
import sharp from "sharp"
import { imageUrls, localReference, convertImage } from "./image-localization.mjs"

test("find Markdown, HTML, query-string and duplicate images without ordinary blog links", () => {
  const text =
    '![a](https://host/a.png) <img src="https://host/a.png">\n![b](https://host/b.jpg?x=1&y=2) [blog](https://host/post)'
  assert.deepEqual(imageUrls(text), ["https://host/a.png", "https://host/b.jpg?x=1&y=2"])
})

test("references work for nested documents and keep private images inside Private", () => {
  assert.equal(
    localReference("D:/blog/content/Public/notes/file.md", "D:/blog/content/_local-images/a.webp"),
    "../../_local-images/a.webp",
  )
  assert.equal(
    localReference(
      "D:/blog/content/Private/file.md",
      "D:/blog/content/Private/_local-images/a.webp",
    ),
    "./_local-images/a.webp",
  )
})

test("PNG conversion preserves dimensions, transparency and exact pixels", async () => {
  const input = await sharp({
    create: {
      width: 30,
      height: 18,
      channels: 4,
      background: { r: 20, g: 80, b: 150, alpha: 0.5 },
    },
  })
    .png()
    .toBuffer()
  const result = await convertImage(input)
  assert.equal(result.extension, ".webp")
  assert.equal(result.metadata.width, 30)
  assert.equal(result.metadata.height, 18)
  assert.equal(result.metadata.hasAlpha, true)
  assert.deepEqual(await sharp(result.data).raw().toBuffer(), await sharp(input).raw().toBuffer())
})

test("SVG remains vector data rather than being rasterized", async () => {
  const input = Buffer.from(
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="red"/></svg>',
  )
  const result = await convertImage(input)
  assert.equal(result.extension, ".svg")
  assert.deepEqual(result.data, input)
})

test("invalid image payload is rejected", async () => {
  await assert.rejects(convertImage(Buffer.from("<html>error</html>")))
})

test("animated GIF conversion preserves both frames and timing", async () => {
  const pixels = Buffer.from([
    255, 0, 0, 255, 0, 0, 255, 0, 0, 255, 0, 0, 0, 0, 255, 0, 0, 255, 0, 0, 255, 0, 0, 255,
  ])
  const input = await sharp(pixels, { raw: { width: 2, height: 4, channels: 3, pageHeight: 2 } })
    .gif({ delay: [100, 200], loop: 0 })
    .toBuffer()
  const result = await convertImage(input)
  assert.equal(result.metadata.pages, 2)
  assert.equal(result.metadata.pageHeight, 2)
  assert.deepEqual(result.metadata.delay, [100, 200])
})

test("JPEG orientation is applied when EXIF metadata is stripped", async () => {
  const input = await sharp({ create: { width: 30, height: 18, channels: 3, background: "red" } })
    .jpeg()
    .withMetadata({ orientation: 6 })
    .toBuffer()
  const result = await convertImage(input)
  assert.equal(result.metadata.width, 18)
  assert.equal(result.metadata.height, 30)
})
