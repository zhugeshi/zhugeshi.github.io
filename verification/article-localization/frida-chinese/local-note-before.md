目前来说，我的环境搭建在 scode_workspace\frida\frida-vscode 中，通过 uv 启动 frida 环境

一些常用的指令：

```shell
# 显示所有的运行进程
uv run frida-ps -U

# 显示所有的安装了的包
uv run frida-ps -Uai
```

## 参考文章

以下均为 Frida 官方文档，建议按“安装 → 快速入门 → Android → Functions → Messages”的顺序阅读，API 文档用于随时查阅。

- [安装指南](../../_reference-articles/60d3eea0ac7d0a7181aa.md)：了解 Frida 与 frida-tools 的安装方式，作为环境配置的入口。 [原文](https://frida.re/docs/installation/)
- [快速入门](../../_reference-articles/967afe6f2630a552c1e1.md)：通过官方示例理解 Frida 的基本工作方式和函数跟踪流程。 [原文](https://frida.re/docs/quickstart/)
- [Android 使用教程](../../_reference-articles/8fd4fee1b437578d0c77.md)：整理 Android 设备连接、运行环境和基础函数跟踪的使用方法。 [原文](https://frida.re/docs/android/)
- [Functions：函数操作入门](../../_reference-articles/fbd2b6ba838cae338738.md)：学习观察函数调用、参数和返回结果，以及 Native 层函数交互的基本概念。 [原文](https://frida.re/docs/functions/)
- [Messages：脚本消息通信](../../_reference-articles/938a77b7186b601279eb.md)：理解注入脚本与 Python 宿主之间如何发送、接收消息及处理脚本错误。 [原文](https://frida.re/docs/messages/)
- [JavaScript API 参考](../../_reference-articles/ff62626d61101f953a7c.md)：按需查询 Java、Process、Module、Interceptor 等接口的参数和行为。 [原文](https://frida.re/docs/javascript-api/)
