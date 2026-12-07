import fs from "node:fs/promises"
import path from "node:path"
import { createHash } from "node:crypto"
import { fileURLToPath, pathToFileURL } from "node:url"
import sharp from "sharp"

const project = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
const content = path.join(project, "content")
const work = path.join(project, "verification", "image-localization")
const urlPattern = /https?:\/\/[^\s<>"'\)\]\}]+/g
const imagePattern = /\.(?:png|jpe?g|gif|webp|svg|avif|bmp|ico)(?:[?#]|$)/i
const hash = (data) => createHash("sha256").update(data).digest("hex")

export function imageUrls(text) {
  return [...new Set((text.match(urlPattern) ?? []).filter((url) => imagePattern.test(url)))]
}

export function localReference(file, target) {
  const relative = path.relative(path.dirname(file), target).split(path.sep).join("/")
  return relative.startsWith(".") ? relative : `./${relative}`
}

export async function convertImage(input) {
  const metadata = await sharp(input, { animated: true }).metadata()
  if (metadata.format === "svg") return { data: input, extension: ".svg", metadata }
  const data = await sharp(input, { animated: true })
    .rotate()
    .webp({
      lossless: metadata.format === "png" || metadata.format === "gif",
      quality: 88,
      effort: 5,
    })
    .toBuffer()
  const result = await sharp(data, { animated: true }).metadata()
  const swap = [5, 6, 7, 8].includes(metadata.orientation)
  if (
    result.width !== (swap ? metadata.height : metadata.width) ||
    result.height !== (swap ? metadata.width : metadata.height) ||
    (result.pages ?? 1) !== (metadata.pages ?? 1)
  ) {
    throw new Error("Image dimensions/frame count changed")
  }
  return { data, extension: ".webp", metadata: result }
}

async function walk(directory) {
  const files = []
  for (const entry of await fs.readdir(directory, { withFileTypes: true })) {
    if (entry.name === ".obsidian" || entry.name === "_local-images") continue
    const filename = path.join(directory, entry.name)
    if (entry.isDirectory()) files.push(...(await walk(filename)))
    else if (/\.(md|html|css|ya?ml)$/i.test(entry.name)) files.push(filename)
  }
  return files
}

async function download(url) {
  let failure
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const response = await fetch(url.replaceAll("&amp;", "&"), {
        signal: AbortSignal.timeout(35000),
        headers: {
          "User-Agent": "Mozilla/5.0 (BlogImageLocalizer)",
          Referer: new URL(url).hostname.endsWith("csdnimg.cn")
            ? "https://blog.csdn.net/"
            : `${new URL(url).origin}/`,
        },
      })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      const data = Buffer.from(await response.arrayBuffer())
      if (!data.length) throw new Error("Empty response")
      await sharp(data, { animated: true }).metadata()
      return data
    } catch (error) {
      failure = error
      await new Promise((resolve) => setTimeout(resolve, 500 * (attempt + 1)))
    }
  }
  throw failure
}

async function main() {
  sharp.concurrency(1)
  sharp.cache({ memory: 32, files: 0, items: 32 })
  await fs.mkdir(work, { recursive: true })
  const manifestPath = path.join(work, "manifest.json")
  let previous = { images: [], documents: [] }
  try {
    previous = JSON.parse(await fs.readFile(manifestPath, "utf8"))
  } catch (e) {
    if (e.code !== "ENOENT") throw e
  }
  const images = new Map(previous.images.map((item) => [item.url, item]))
  const documents = new Map(previous.documents.map((item) => [item.file, item]))
  const sources = []
  const references = new Map()
  for (const file of await walk(content)) {
    const bytes = await fs.readFile(file)
    const text = bytes.toString("utf8")
    const urls = imageUrls(text)
    if (!urls.length) continue
    const relative = path.relative(content, file).split(path.sep).join("/")
    const privateFile = relative.startsWith("Private/")
    sources.push({ file, relative, text, urls, privateFile })
    for (const url of urls) {
      if (!references.has(url)) references.set(url, [])
      references.get(url).push(relative)
    }
    if (!documents.has(relative)) {
      const backup = path.join(work, "backup", relative)
      await fs.mkdir(path.dirname(backup), { recursive: true })
      await fs.writeFile(backup, bytes, { flag: "wx" })
      documents.set(relative, { file: relative, originalSha256: hash(bytes) })
    }
  }
  console.log(`Found ${references.size} remote images in ${sources.length} documents`)
  const jobs = [...references.keys()]
  let cursor = 0
  let completed = 0
  const failures = []
  await Promise.all(
    Array.from({ length: 6 }, async () => {
      while (cursor < jobs.length) {
        const url = jobs[cursor++]
        try {
          let item = images.get(url)
          if (!item || !(await fs.stat(path.join(work, item.optimized)).catch(() => null))) {
            const key = hash(url).slice(0, 24)
            const originalFile = path.join(work, "originals", key)
            let original = await fs.readFile(originalFile).catch(() => null)
            if (!original) {
              original = await download(url)
              await fs.mkdir(path.dirname(originalFile), { recursive: true })
              await fs.writeFile(originalFile, original)
            }
            const converted = await convertImage(original)
            const optimized = `optimized/${key}${converted.extension}`
            await fs.mkdir(path.join(work, "optimized"), { recursive: true })
            await fs.writeFile(path.join(work, optimized), converted.data)
            item = {
              url,
              key,
              optimized,
              originalBytes: original.length,
              localBytes: converted.data.length,
              originalSha256: hash(original),
              localSha256: hash(converted.data),
              width: converted.metadata.width,
              height: converted.metadata.height,
              pages: converted.metadata.pages ?? 1,
              targets: [],
            }
            images.set(url, item)
          }
          for (const relative of references.get(url)) {
            const prefix = relative.startsWith("Private/")
              ? "Private/_local-images"
              : "_local-images"
            const target = `${prefix}/${path.basename(item.optimized)}`
            await fs.mkdir(path.dirname(path.join(content, target)), { recursive: true })
            await fs.copyFile(path.join(work, item.optimized), path.join(content, target))
            if (!item.targets.includes(target)) item.targets.push(target)
          }
        } catch (error) {
          failures.push({ url, error: error.message, documents: references.get(url) })
          console.error(`FAILED ${url}: ${error.message}`)
        }
        completed++
        if (completed % 25 === 0 || completed === jobs.length)
          console.log(`Processed ${completed}/${jobs.length}`)
      }
    }),
  )
  let changed = 0
  for (const source of sources) {
    let updated = source.text
    for (const url of source.urls.sort((a, b) => b.length - a.length)) {
      if (failures.some((item) => item.url === url)) continue
      const item = images.get(url)
      const prefix = source.privateFile ? "Private/_local-images" : "_local-images"
      const target = path.join(content, prefix, path.basename(item.optimized))
      updated = updated.replaceAll(url, localReference(source.file, target))
    }
    if (updated !== source.text) {
      // Do not overwrite concurrent edits.
      if ((await fs.readFile(source.file, "utf8")) !== source.text)
        throw new Error(`Concurrent edit: ${source.relative}`)
      await fs.writeFile(source.file, updated, "utf8")
      changed++
    }
    documents.get(source.relative).localSha256 = hash(Buffer.from(updated))
  }
  const list = [...images.values()].sort((a, b) => a.url.localeCompare(b.url))
  const summary = {
    images: list.length,
    documents: documents.size,
    changedThisRun: changed,
    originalBytes: list.reduce((sum, item) => sum + item.originalBytes, 0),
    localBytes: list.reduce((sum, item) => sum + item.localBytes, 0),
    failures: failures.length,
  }
  await fs.writeFile(
    manifestPath,
    JSON.stringify(
      { summary, images: list, documents: [...documents.values()], failures },
      null,
      2,
    ),
  )
  console.log(JSON.stringify(summary, null, 2))
  if (failures.length) process.exitCode = 1
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  main().catch((error) => {
    console.error(error)
    process.exitCode = 1
  })
}
