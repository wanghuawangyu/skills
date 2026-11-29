# Rust 单元测试写法参考

目录：断言 · Result · panic · 异步 · 状态与迭代器 · mock · 临时文件 · 属性测试 · 参数化 · 私有项 · 常见坑

## 1. 断言

```rust
assert_eq!(actual, expected);
assert_ne!(a, b);
assert!(cond, "附带上下文: {cond:?}");

// 浮点
assert!((v - 1.0_f64).abs() < 1e-9, "v = {v}");

// 集合无序比较
assert_eq!(set, HashSet::from([1, 2, 3]));

// 结构体整体比较需要 PartialEq；否则逐字段断言
```

断言消息里用 `{x:?}` 而非 `{}`，可在失败时打印结构体。

## 2. 返回 Result 的测试

```rust
#[test]
fn ut_001_parse_ok() -> Result<(), ParseError> {
    let ast = parse("1 + 2")?;
    assert_eq!(ast, Ast::Add(Box::new(Ast::Int(1)), Box::new(Ast::Int(2))));
    Ok(())
}
```

比 `unwrap()` 好在失败时打印 `Err` 内容。

## 3. panic 测试

```rust
#[test]
#[should_panic(expected = "index out of bounds")]
fn ut_002_index_panics() {
    let _ = get(&[], 0);
}
```

`expected` 必须是 panic 消息的子串；不要用它断言 `assert!` 失败（那属于测试自身 bug）。

## 4. 异步（仅当已有 tokio dev-dep）

```rust
#[tokio::test]
async fn ut_003_fetch_ok() {
    let v = fetch(1).await.unwrap();
    assert_eq!(v, 42);
}
```

需要多线程 runtime 时用 `#[tokio::test(flavor = "multi_thread", worker_threads = 2)]`。未引入 tokio 时不要新增依赖，改用同步接口或 `std::thread`。

## 5. 状态与迭代器

```rust
#[test]
fn ut_004_drain_then_none() {
    let mut it = 1..=2;
    assert_eq!(it.next(), Some(1));
    assert_eq!(it.next(), Some(2));
    assert_eq!(it.next(), None);
    assert_eq!(it.next(), None); // 耗尽后仍为 None
}

#[test]
fn ut_005_mutation_exposed() {
    let mut s = Counter::default();
    s.inc();
    s.inc();
    assert_eq!(s.value(), 2);
}
```

## 6. 私有项

测试模块是源模块的子模块，`use super::*;` 即可直接调用私有函数、访问私有字段：

```rust
use super::*;

#[test]
fn ut_006_private_helper() {
    assert!(is_ident_start('_'));
    assert!(!is_ident_start('1'));
}
```

## 7. mock 与桩

- 已有 `mockall` dev-dep：`#[cfg_attr(test, automock)]` + `MockRepo::new()`。
- 没有：手写桩实现 trait 更轻，避免新增依赖：

```rust
struct StubRepo { items: Vec<Item> }
impl Repo for StubRepo {
    fn all(&self) -> &[Item] { &self.items }
}
```

## 8. 临时文件

```rust
#[test]
fn ut_007_writes_file() -> std::io::Result<()> {
    let dir = tempfile::tempdir()?;
    let path = dir.path().join("out.txt");
    write_report(&path, "hi")?;
    assert_eq!(std::fs::read_to_string(&path)?, "hi");
    Ok(())
}
```

`tempfile` 未在 dev-deps 中时，用 `std::env::temp_dir()` + 唯一名（含 `std::process::id()`），测试结束清理。不要依赖当前工作目录。

## 9. 属性测试（仅当已有 proptest）

```rust
proptest! {
    #[test]
    fn ut_008_roundtrip(s in "[a-z]{0,20}") {
        prop_assert_eq!(decode(&encode(&s))?, s);
    }
}
```

## 10. 参数化（仅当已有 test_case / rstest）

```rust
#[test_case("", 0 ; "空串")]
#[test_case("a", 1 ; "单字符")]
fn ut_009_len(s: &str, n: usize) {
    assert_eq!(count(s), n);
}
```

## 11. 常见坑

| 坑 | 现象 | 正确做法 |
|---|---|---|
| 测试并列在 `mod tests` 外 | 找不到私有项 / 模块未编译 | 全部放进 `mod tests { ... }` |
| 两个 `mod tests` | `duplicate definitions` | 合并为一个 |
| `#[path]` 基准错 | 编译失败或加载错文件 | 相对源文件所在目录 |
| 全局状态 | 并行测试互相干扰 | 注入依赖，或 `serial_test`（已有才用） |
| 时间 | 跨天失败 | 注入 clock |
| `assert_eq!(a, b)` 无消息 | 失败信息不足 | 加 `"{a:?} != {b:?}"` |
| 只测 `is_ok()` | 通过但没验证行为 | 断言具体返回值 |
