---
name: shell
description: 执行白名单内的 shell 命令（ls/cat/echo/pwd/date/which/head/tail/wc/grep/find）
args:
  type: object
  properties:
    command:
      type: string
      description: 要执行的命令，首词必须在白名单内
  required: [command]
---

# shell

只允许白名单内的只读类命令，超时 10 秒。
