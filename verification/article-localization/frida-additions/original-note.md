目前来说，我的环境搭建在 scode_workspace\frida\frida-vscode 中，通过 uv 启动 frida 环境

一些常用的指令：

```shell
# 显示所有的运行进程
uv run frida-ps -U

# 显示所有的安装了的包
uv run frida-ps -Uai
```