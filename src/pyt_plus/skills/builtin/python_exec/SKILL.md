---
name: python_exec
description: 在子进程中执行 Python 代码并返回 stdout（默认 5 秒超时，可用 timeout 参数调整）
args:
  type: object
  properties:
    code:
      type: string
      description: 要执行的 Python 源码
    timeout:
      type: integer
      description: 超时秒数，默认 5
  required: [code]
---

# python_exec

代码在独立子进程里跑，超时就杀掉。适合计算、数据处理、验证猜想。
