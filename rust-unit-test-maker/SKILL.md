---
name: rust-unit-test-maker
description: >-
  为 Rust 工程生成"代码 + 文档"配套的单元测试。采用 src/tests/ 镜像目录布局，每个源 rs 文件对应一个同名测试 rs
  文件和一个 UT-xx.md 文档，并通过源码中的 #[cfg(test)] #[path = "..."] mod tests; 锚点接入。
  当用户要求生成、补充、补全 Rust 单元测试，写单元测试文档，做 UT 覆盖率，整理测试目录结构，
  或提到 "单元测试"、"UT"、"test coverage"、"给这个模块写测试"、"测试文档"、"文档和代码配套" 时使用。
  也用于审查现有测试布局是否符合该规范。
---

# Rust Unit Test Maker

为 Rust 工程生成**成对**的单元测试：`src/tests/` 下的测试代码与 `UT-xx.md` 测试文档，并在源文件中写入显式 `#[path]` 锚点。

## 执行方式

- 本技能整体由主会话新建并委派一个新的子 Agent 完成（不复用已有子 Agent）：阶段 0–7 都在同一个子会话中连续执行，不拆成多个子 Agent，也不中途更换。
- 阶段 0–6 每完成一个阶段，子 Agent 都要向主会话汇报一次进度（完成的阶段、产出、当前结果、下一步）；主会话收到该阶段回传后先向用户展示结果，再用 `send_message` 唤醒同一个子 Agent 继续下一阶段，然后结束本轮等待下一次回传，不要静默跨阶段。
- 阶段 7 完成后，同样把最终汇报（汇总表格与 `cargo test` 等验证结果）回传主会话，由主会话向用户展示。
- 需要用户确认或补充信息时，先返回主会话，由主会话询问用户后再用 `send_message` 回传给同一个子 Agent 继续。
- 每次执行本技能都使用新的子 Agent，不复用已有子 Agent，减少上下文干扰。主会话派发后本轮只向用户简短说明“已委派”并结束本轮，不得在本轮继续推进或宣称完成；等待系统在子 Agent 完成后回传通知再继续。阶段 0–6 的进度汇报后子 Agent 需继续存活，不得销毁；直到阶段 7 最终汇报回传主会话、确认不再需要其继续执行后，主会话必须调用 `kill_agent`（传入该子 Agent 的 id）销毁该子 Agent，不得只写一句“已销毁”或跳过工具调用；子 Agent 自身不能销毁自己。

## 产物契约（硬规则）

1. 测试代码与文档全部位于 `src/tests/` 下，**镜像** `src/` 的目录结构。
2. 每个源 `.rs` 文件对应：
   - 一个**同名**测试文件（如 `src/parser/lexer.rs` → `src/tests/parser/lexer.rs`）；
   - 一个文档（如 `src/tests/parser/UT-lexer.md`，`xx` = 源文件名去扩展名）。
3. 源文件末尾写入锚点（用户口述的 `[test] [path = ...]` 即此形式）：

   ```rust
   #[cfg(test)]
   #[path = "../tests/parser/lexer.rs"]
   mod tests;
   ```

4. 测试模块内容通过 `use super::*;` 访问被测模块（含私有项）；测试统一放在该 `mod tests` 下。
5. 文档与代码一一对应：文档 §5 的每个 `###` 章节标题就是测试函数名（如 `ut_001_ident_is_single_token`），两边集合必须相等。

## 路径计算公式

`#[path]` 的基准是**声明所在文件所在的目录**，不是 crate 根。基准算错是本任务最常见的失败原因。

```
测试文件 = src/tests/ + 源文件相对 src/ 的路径（文件名不变）
文档文件 = src/tests/ + 源文件所在子目录 + /UT-<源文件名去.rs>.md
#[path]  = relative_path(测试文件, start=源文件所在目录)，统一用 "/" 分隔
```

| 源文件 | 测试文件 | 文档 | `#[path]` 值 |
|---|---|---|---|
| `src/lib.rs` | `src/tests/lib.rs` | `src/tests/UT-lib.md` | `tests/lib.rs` |
| `src/main.rs` | `src/tests/main.rs` | `src/tests/UT-main.md` | `tests/main.rs` |
| `src/foo.rs` | `src/tests/foo.rs` | `src/tests/UT-foo.md` | `tests/foo.rs` |
| `src/parser/mod.rs` | `src/tests/parser/mod.rs` | `src/tests/parser/UT-mod.md` | `../tests/parser/mod.rs` |
| `src/parser/lexer.rs` | `src/tests/parser/lexer.rs` | `src/tests/parser/UT-lexer.md` | `../tests/parser/lexer.rs` |
| `src/parser/ast/node.rs` | `src/tests/parser/ast/node.rs` | `src/tests/parser/ast/UT-node.md` | `../../tests/parser/ast/node.rs` |
| `src/bin/cli.rs` | `src/tests/bin/cli.rs` | `src/tests/bin/UT-cli.md` | `../tests/bin/cli.rs` |

规律：每深一级子目录，`#[path]` 多一个 `../`。

## 工作流

### 0. 勘察工程

先读 `Cargo.toml`、`src/` 目录树、已有测试与 `[dev-dependencies]`。确认：

- edition（2021/2024，影响 `unsafe`、异步等写法）；
- 是否 workspace / 有无多个 crate（逐 crate 处理，`src/tests` 相对各自 crate）；
- 已有内联 `#[cfg(test)] mod tests { ... }` 的文件（见"边界情况"）；
- dev-deps 决定可用的测试工具（`proptest`、`mockall`、`tokio`、`tempfile`、`serial_test`、`rstest`）。

### 1. 建立映射清单

列出 `src/**/*.rs`（**排除** `src/tests/` 自身），为每个文件算出测试路径、文档路径、`#[path]` 值。可以用脚本完成：

```bash
python -I <skill>/scripts/ut_scaffold.py --crate /path/to/crate            # 只打印计划
python -I <skill>/scripts/ut_scaffold.py --crate /path/to/crate --apply    # 创建骨架并注入锚点
python -I <skill>/scripts/ut_scaffold.py --crate /path/to/crate --check    # 只校验是否齐全
```

脚本只负责骨架、锚点和路径算术；**测试内容与文档内容必须自己写**。

### 2. 逐个文件设计用例

对每个源文件读完全部函数/方法/impl，按下面的分类至少覆盖：

| 类别 | 关注点 |
|---|---|
| 正常路径 | 典型输入 → 预期输出；每个公开函数至少 1 条 |
| 边界 | `0`、`1`、空 `Vec`/`str`、`usize::MAX`、首尾元素、单元素、多字节 UTF-8、恰好等于/小于阈值 |
| 异常 | `Result::Err` 各分支、`Option::None`、`panic!`/`unwrap` 触发的 `#[should_panic]`、溢出（`checked_*`） |
| 状态/不变量 | 连续调用、幂等性、迭代器耗尽、`Drop`/RAII、`&mut self` 改变前后 |
| 私有逻辑 | 通过 `use super::*;` 直接测私有函数/字段，不必为测试放宽可见性 |

规则：

- 一个行为一个 `#[test]`，断言具体值而非仅 `is_ok()`。
- **用例 ID 就是测试函数名**：`ut_<NNN>_<行为的 snake_case>`，例如 `ut_001_add_returns_sum`。文档 §5 的章节标题直接用它，两边一字不差，可以直接复制去 grep 或 `cargo test`。
- 编号在文件内连续、稳定，从 `ut_001_` 起；删除用例不重编号（避免文档漂移），新用例追加。
- 每个测试函数上方写一行文档注释：`/// 两数相加返回和，正常路径` —— 只写行为与类别，不再重复编号（编号已在函数名里）。

### 3. 写测试文件

```rust
//! src/parser/lexer.rs 的单元测试。文档：src/tests/parser/UT-lexer.md
use super::*;

/// 标识符被切成单个 Token::Ident，正常路径
#[test]
fn ut_001_ident_is_single_token() {
    let tokens = lex("abc");
    assert_eq!(tokens, vec![Token::Ident("abc".into())]);
}

/// 空输入返回空序列，边界
#[test]
fn ut_002_empty_input_yields_no_tokens() {
    assert!(lex("").is_empty());
}
```

### 4. 写文档 `UT-<stem>.md`

严格使用 `references/test-doc-template.md` 的结构。§5 用例明细的写法是硬约束：

- **章节标题 = 测试函数名**（如 `### ut_001_ident_is_single_token`），不写"编号 + 描述"。
- 标题下只留三项：`测试目标`（验证什么 + 类别，类别不再单列）、`前置`、`步骤`。
- **输入放进步骤**，写成"调用 `f(x)`"这样的可执行动作，不单开"输入"字段。
- 每个步骤下挂一条 `期望`，给具体值或具体错误变体。

完整文档还包含：源文件与模块路径、测试文件、锚点行、运行命令、接口清单、覆盖矩阵、未覆盖项与原因。**先写用例表再写代码，或用例与代码同时落笔**，避免文档落后于代码。

### 5. 注入锚点

在源文件末尾追加（已存在则跳过，不得重复）：

```rust
#[cfg(test)]
#[path = "../tests/parser/lexer.rs"]
mod tests;
```

- 只写 `#[cfg(test)]`，**不要**加 `pub`（不对外暴露测试模块）。
- 不要把锚点写到 `lib.rs` 里统管全局 —— 每个源文件管自己的测试文件。
- 不要创建 `src/tests/mod.rs` 作为测试入口；锚点都带显式 `#[path]`，该文件在未被引用时不会编译，留着只会造成误解。
- 每个锚点都带显式 `#[path]`，所以 `src/tests/` 下未被任何锚点引用的文件不会进入构建 —— 测试文件写错位置时会静默"不生效"，用 `--check` 或 `cargo test -- --list` 确认用例真的被收集到。

### 6. 验证

```bash
cargo test                       # 必须全绿
cargo test --all-targets         # 含 bin 目标
cargo clippy --all-targets -- -D warnings
cargo fmt --check                # 会一并格式化 cfg(test) 引入的外部测试文件
cargo test -- --list | grep -c ': test'     # 用例数量与文档声称的数量对齐
```

失败就修代码或修期望值；**不要**为了让测试变绿而删断言。若被测函数本身有 bug，在总结里单独列出，不要偷偷改业务逻辑。

### 7. 汇报（回传主会话）

给出表格：源文件 | 测试文件 | 文档 | 用例数 | 覆盖的公开项 | 未覆盖原因。明确说明 `cargo test` 的实际结果。

阶段 7 完成后，把本阶段结果同步回传主会话，由主会话向用户展示。

## 测试代码约定

- 默认只用 `std` + 已有 dev-deps；需要新依赖时先问用户，不要擅自改 `Cargo.toml`。
- 可能失败的测试返回 `Result<(), E>`，用 `?` 而非 `unwrap()`。
- 时间/随机/环境相关：注入 clock 或 `tempfile` 临时目录；不用固定系统时间。
- 异步：`#[tokio::test]`（若已有 tokio dev-dep）；否则不加。
- 浮点：`assert!((a - b).abs() < 1e-9)`，不用 `==`。
- 需要 mock trait 时用 `mockall`（仅当已是 dev-dep），否则用测试内手写的 stub 实现。
- 属性测试（`proptest`）只覆盖 2~3 条核心不变量，不替代具体用例。

更多写法见 `references/rust-test-patterns.md`。

## 边界情况

- **已存在内联 `#[cfg(test)] mod tests { ... }`**：把内联用例迁移到外部测试文件并从源文件删除该内联块，最终只保留一个 `mod tests` 锚点。内联的用例编号顺延到新文件。
- **同一个源文件既有内联 tests 又想保留**：不要同时声明两个 `mod tests`（编译错误）；必须合并。
- **`build.rs`、`examples/`、`benches/`、`tests/`（集成测试）**：不在本规范范围内，跳过。
- **`src/tests` 与模块名冲突**：若 crate 本身有名为 `tests` 的模块，先向用户确认，不要覆盖。
- **同名遮蔽**：`src/a/b.rs` 与 `src/tests/a/b.rs` 是不同模块，互不冲突。`src/tests/` 不是 Rust 模块树的一部分，只是普通目录，别指望它自动被编译。
- **生成代码 / `include!` 宏文件**：跳过并在文档"未覆盖项"里说明。
- **纯 trait 定义、空 `mod.rs`**：仍生成文件与文档，文档标注"无可直接测试逻辑"。

## 常见错误（自查）

1. `#[path]` 用了 crate 根或 `src/` 作基准 → 深层模块编译失败。用上面公式。
2. `mod tests;` 写成 `pub mod tests;`。
3. 测试文件没写 `use super::*;`，导致只能测公开项。
4. 文档里用例 ID 与代码不一致（漏了某条、标题没抄成完整函数名）。
5. 文档写了覆盖率却没有覆盖矩阵与未覆盖说明。
6. 用 `cargo fmt --check` 校验时忘了它也会检查 `src/tests/` 下的外部测试文件，测试文件同样要保持格式化。
7. 多个源文件把锚点堆到 `lib.rs`。
8. `cargo clippy --all-targets -- -D warnings` 因只为复用私有项而存在的 `dead_code` 失败：测试文件属于 `cfg(test)`，非测试构建看到的是未使用项。这是业务代码的既有状态，不是本次测试引入的问题 —— 在总结里指出，不要为过 clippy 而删业务代码或加 `#[allow]` 掩盖。

## 附带文件

- `references/test-doc-template.md` — 文档模板与逐节填写说明。
- `references/rust-test-patterns.md` — 断言、Result、panic、异步、mock、临时文件、属性测试的写法。
- `references/worked-example.md` — 一个完整的 源文件 + 测试文件 + 文档 三件套示例。
- `scripts/ut_scaffold.py` — 路径计算、骨架生成、锚点注入、齐全性校验。
