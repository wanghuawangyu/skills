# 单元测试文档模板

以 `src/parser/lexer.rs` 为例，对应文档路径 `src/tests/parser/UT-lexer.md`。

---

```markdown
# UT-lexer：lexer 模块单元测试

## 1. 基本信息

| 项 | 值 |
|---|---|
| 源文件 | `src/parser/lexer.rs` |
| 模块路径 | `crate::parser::lexer` |
| 测试文件 | `src/tests/parser/lexer.rs` |
| 锚点 | `#[cfg(test)] #[path = "../tests/parser/lexer.rs"] mod tests;` |
| 用例数 | 12 |
| 覆盖公开项 | `Lexer::new`、`Lexer::next_token`、`tokenize` |
| 未覆盖项 | `Lexer::peek_wide`（生成代码，见 §6） |

## 2. 被测范围

一句话说明该模块职责，以及测试边界的划定理由（为什么某些内容不在此文件测）。

## 3. 依赖与环境

- 测试依赖：`std`、`test_case`（dev-dep）
- 外部资源：无 / `tempfile` 临时目录
- 前置条件：无 / 需要 `MockClock`

## 4. 接口清单

| 编号 | 被测项 | 签名 | 可见性 | 对应用例 |
|---|---|---|---|---|
| I-1 | `tokenize` | `fn tokenize(&str) -> Vec<Token>` | `pub` | `ut_001` ~ `ut_006` |
| I-2 | `Lexer::next_token` | `fn next_token(&mut self) -> Option<Token>` | `pub` | `ut_007` ~ `ut_010` |
| I-3 | `is_ident_start` | `fn is_ident_start(char) -> bool` | 私有 | `ut_011` ~ `ut_012` |

## 5. 用例明细

章节标题就是测试函数名，与 `src/tests/parser/lexer.rs` 里的 `fn` 一一对应，可直接复制去 grep / 运行。

### ut_001_ident_is_single_token

- 测试目标：标识符切分为单个 Ident Token，正常路径
- 前置：无
- 步骤：
    1. 调用 `tokenize("abc")`
        - 期望：返回 `[Token::Ident("abc")]`，长度 1

### ut_002_empty_input_yields_no_tokens

- 测试目标：空输入不产生任何 token 且不 panic，边界
- 前置：无
- 步骤：
    1. 调用 `tokenize("")`
        - 期望：返回空 `Vec`

### ut_003_unknown_char_errors

- 测试目标：非法字符返回带字符内容的错误，异常
- 前置：无
- 步骤：
    1. 调用 `tokenize("@")`
        - 期望：`Err(LexError::UnexpectedChar('@'))`

### ut_009_next_token_after_exhaustion

- 测试目标：迭代器耗尽后持续返回 None，状态/不变量
- 前置：已用 `Lexer::new("a")` 构造并取出全部 token
- 步骤：
    1. 再次调用 `next_token()`
        - 期望：`None`
    2. 第三次调用 `next_token()`
        - 期望：仍为 `None`（不 panic、不回到首个 token）

<!-- 每个用例重复上述结构；用例编号在函数名中连续，不跳号 -->

## 6. 覆盖矩阵

| 被测项 | 行覆盖关注点 | 用例 | 状态 |
|---|---|---|---|
| `tokenize` | 空/单 token/多 token/非法字符 | `ut_001` ~ `ut_003` | 已覆盖 |
| `Lexer::next_token` | 耗尽后返回 `None` | `ut_009` | 已覆盖 |
| `Lexer::peek_wide` | 宽字符分支 | — | 未覆盖：生成代码，无稳定入口 |

## 7. 未覆盖项与风险

- `Lexer::peek_wide`：由 `#[derive]` 生成，无稳定公开入口，改为集成测试覆盖。
- 潜在风险：`tokenize` 对超长输入（> 1 MiB）未做压力测试，资源受限场景需补充基准。

## 8. 运行方式

```bash
cargo test --lib parser::lexer::tests
```
```

---

## 填写要点

- **标题即函数名**：§5 每个 `###` 标题必须与测试文件中的 `fn` 名完全一致（含 `ut_` 前缀与编号）。校验方式：`grep -oP '^### \K\w+' src/tests/parser/UT-lexer.md` 与 `grep -oP 'fn \K\w+(?=\()' src/tests/parser/lexer.rs` 两边应相等。
- **测试目标写全**：一句话说清"验证什么 + 属于哪类"（正常路径 / 边界 / 异常 / 状态不变量），类别不再单列。
- **输入写在步骤里**：每个步骤是一个可执行动作，具体的输入值、构造参数都放进步骤文案，不要单独开"输入"字段。
- **每个步骤都要有期望**：期望作为该步骤的子项，给具体值或具体错误变体。
- **返回类型写清**：`Result`/`Option` 要写明具体 `Err` 变体，不要只写"报错"。
- **边界要给具体值**：写 `usize::MAX`、`""`、`vec![]`，不要写"极端值"。
- **未覆盖必须给原因**，不能留空；宁可写"当前不做"。
- **用例数**在 §1 与 §5 的 `###` 条数一致，`cargo test` 实际数量也要一致；不一致就修文档。
- 文档语言跟随工程既有文档（默认中文）。
