# 完整示例：源文件 + 测试文件 + 文档

假设 crate `calc`，源文件 `src/ops/math.rs`。

## 1. 源文件 `src/ops/math.rs`（注入锚点后的末尾）

```rust
/// 整数除法，除数为 0 返回 None。
pub fn safe_div(a: i64, b: i64) -> Option<i64> {
    if b == 0 { None } else { Some(a / b) }
}

/// 判断是否为 2 的幂（0 不是）。
fn is_power_of_two(n: u64) -> bool {
    n != 0 && (n & (n - 1)) == 0
}

#[cfg(test)]
#[path = "../tests/ops/math.rs"]
mod tests;
```

注意：`src/ops/math.rs` 在 `src/ops/` 下，所以是 `../tests/ops/math.rs`。

## 2. 测试文件 `src/tests/ops/math.rs`

```rust
//! src/ops/math.rs 的单元测试。文档：src/tests/ops/UT-math.md
use super::*;

/// 两数相除返回商，正常路径
#[test]
fn ut_001_safe_div_returns_quotient() {
    assert_eq!(safe_div(7, 2), Some(3));
}

/// 除数为 0 返回 None，异常
#[test]
fn ut_002_safe_div_by_zero_is_none() {
    assert_eq!(safe_div(1, 0), None);
}

/// 负数除法向零截断，边界
#[test]
fn ut_003_safe_div_truncates_toward_zero() {
    assert_eq!(safe_div(-7, 2), Some(-3));
}

/// i64::MIN 自身相除不溢出，边界
#[test]
fn ut_004_safe_div_i64_min() {
    assert_eq!(safe_div(i64::MIN, i64::MIN), Some(1));
}

/// 2 的幂被识别为真，正常路径
#[test]
fn ut_005_power_of_two_true() {
    for n in [1_u64, 2, 4, 8, 1 << 62] {
        assert!(is_power_of_two(n), "{n} 应为 2 的幂");
    }
}

/// 0 与非 2 的幂被识别为假，边界
#[test]
fn ut_006_power_of_two_false() {
    for n in [0_u64, 3, 6, u64::MAX] {
        assert!(!is_power_of_two(n), "{n} 不应为 2 的幂");
    }
}
```

## 3. 文档 `src/tests/ops/UT-math.md`

```markdown
# UT-math：ops::math 模块单元测试

## 1. 基本信息

| 项 | 值 |
|---|---|
| 源文件 | `src/ops/math.rs` |
| 模块路径 | `crate::ops::math` |
| 测试文件 | `src/tests/ops/math.rs` |
| 锚点 | `#[cfg(test)] #[path = "../tests/ops/math.rs"] mod tests;` |
| 用例数 | 6 |
| 覆盖公开项 | `safe_div` |
| 未覆盖项 | 无（`is_power_of_two` 为私有项，已通过 `use super::*` 覆盖） |

## 2. 被测范围

`ops::math` 提供整数除法与位运算判定。仅测本文件的纯函数，不含调用方组合逻辑。

## 3. 依赖与环境

- 测试依赖：`std`
- 外部资源：无
- 前置条件：无

## 4. 接口清单

| 编号 | 被测项 | 签名 | 可见性 | 对应用例 |
|---|---|---|---|---|
| I-1 | `safe_div` | `fn safe_div(i64, i64) -> Option<i64>` | `pub` | `ut_001` ~ `ut_004` |
| I-2 | `is_power_of_two` | `fn is_power_of_two(u64) -> bool` | 私有 | `ut_005` ~ `ut_006` |

## 5. 用例明细

### ut_001_safe_div_returns_quotient

- 测试目标：两数相除返回商，正常路径
- 前置：无
- 步骤：
    1. 调用 `safe_div(7, 2)`
        - 期望：`Some(3)`

### ut_002_safe_div_by_zero_is_none

- 测试目标：除数为 0 时返回 None 而不 panic，异常
- 前置：无
- 步骤：
    1. 调用 `safe_div(1, 0)`
        - 期望：`None`

### ut_003_safe_div_truncates_toward_zero

- 测试目标：负数除法向零截断而非向下取整，边界
- 前置：无
- 步骤：
    1. 调用 `safe_div(-7, 2)`
        - 期望：`Some(-3)`

### ut_004_safe_div_i64_min

- 测试目标：i64::MIN 自身相除不溢出，边界
- 前置：无
- 步骤：
    1. 调用 `safe_div(i64::MIN, i64::MIN)`
        - 期望：`Some(1)`

### ut_005_power_of_two_true

- 测试目标：2 的幂被识别为真，正常路径
- 前置：无
- 步骤：
    1. 对 `1`、`2`、`4`、`8`、`1 << 62` 逐个调用 `is_power_of_two(n)`
        - 期望：每个都返回 `true`

### ut_006_power_of_two_false

- 测试目标：0 与非 2 的幂被识别为假，边界
- 前置：无
- 步骤：
    1. 对 `0`、`3`、`6`、`u64::MAX` 逐个调用 `is_power_of_two(n)`
        - 期望：每个都返回 `false`

## 6. 覆盖矩阵

| 被测项 | 关注点 | 用例 | 状态 |
|---|---|---|---|
| `safe_div` | 正常/零除/负数/极值 | `ut_001` ~ `ut_004` | 已覆盖 |
| `is_power_of_two` | 0/真值/非真值/最大值 | `ut_005` ~ `ut_006` | 已覆盖 |

## 7. 未覆盖项与风险

- 无未覆盖分支。风险：`i64::MIN / -1` 溢出场景未测（该输入会 panic），如业务需要请改为 `checked_div`。

## 8. 运行方式

```bash
cargo test --lib ops::math::tests
```
```

## 校验清单

```bash
cargo test --lib ops::math::tests          # 6 passed

# 文档标题与测试函数名逐条相等
diff <(grep -oP '^### \K\w+' src/tests/ops/UT-math.md | sort) \
     <(grep -oP 'fn \K\w+(?=\()' src/tests/ops/math.rs | sort) && echo IDs_MATCH
```
