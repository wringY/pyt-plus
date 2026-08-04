---
name: web_search
description: 用 DuckDuckGo 搜索网页，返回标题/链接/摘要列表（无需 API Key）
args:
  type: object
  properties:
    query:
      type: string
      description: 搜索关键词
    max_results:
      type: integer
      description: 返回条数，默认 5
  required: [query]
---

# web_search

基于 ddgs 库（DuckDuckGo 非官方接口），无需 API Key。
