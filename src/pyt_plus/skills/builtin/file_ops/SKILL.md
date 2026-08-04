---
name: file_ops
description: 在工作目录内读写文本文件（op=read 读，op=write 写）
args:
  type: object
  properties:
    op:
      type: string
      enum: [read, write]
      description: read=读取文件内容，write=写入（覆盖）文件
    path:
      type: string
      description: 相对工作目录的文件路径，例如 "notes/todo.txt"
    content:
      type: string
      description: op=write 时要写入的内容
  required: [op, path]
---

# file_ops

所有路径都被限制在工作目录（环境变量 PYT_PLUS_WORKDIR，默认 ./workspace）内，
防止 ../ 逃逸。
