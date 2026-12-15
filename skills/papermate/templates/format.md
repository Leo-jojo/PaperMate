---
paper: <论文题目>
variant: <signed | anonymous | 其他>
profile: <这次用的期刊/规则源（用户给的，不是项目内置）>
source_sha256: <papermate docx outline 输出里的 sha256>
---

## 规则清单

<!-- 每条以 `- R<n>` 开头；来源写清楚（稿约第几条 / 样例第几页），给用户确认。
     每条 R 必须被下面的「可判定项」或「需人工确认」引用，否则 check 会 WARN。 -->

- R1 <规则 1（依据：稿约 / 样例第 N 页）>
- R2 <规则 2>

## 角色标注

<!-- `- <outline 段落序号或 T1> | <角色> | <段首文本>`；角色见 docs/format-md.md。
     只标本节会检查的段落也行，但 style / required_roles 依赖这里的标注。 -->

- 1 | title | <段首文本>
- 2 | body | <段首文本>
- T1 | toc |

## 可判定项

<!-- `- key: value | R1, R2`。key 只能用 docs/format-md.md 的固定词汇，未知 key 会 FAIL。 -->

- required_roles: title, body | R1
- anonymous: <作者姓名>, <单位>, <项目号> | R2

## 需人工确认

<!-- 机器判不了的：引注体例、缺失的精确页码、需要作者校对的地方。每条带（R编号）。 -->

- <例：注释体例参照《法学引注手册》，需人工审查（R1）>
