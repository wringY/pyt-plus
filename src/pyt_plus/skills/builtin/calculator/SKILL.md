---
name: calculator
description: 安全地计算数学表达式（加减乘除、幂、括号、math 模块常量如 pi）
args:
  type: object
  properties:
    expression:
      type: string
      description: 数学表达式，例如 "2 + 3 * 4"
  required: [expression]
---

# calculator

用 AST 白名单求值，不是 eval —— 只放行数字、四则运算、幂、括号与少数 math 函数。
