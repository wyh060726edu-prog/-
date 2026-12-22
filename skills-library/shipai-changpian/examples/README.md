# examples/ —— 可跑的最小示例

> ⚠️ 示例里所有数字均为**演示虚构**，不构成任何事实陈述。

| 文件 | 说明 |
|---|---|
| `script.md` | 上游定稿逐字稿的格式示例（`### 选题 N` → `【小节 · 约X秒】` → 正文 → `**【注释】**`） |
| `build-author.mjs` | **可直接运行**：读 `script.md` → 按句读切镜 → 挂组件 → verbatim 断言 → 产出 `author.json` |
| `author.json` | 上一步的产物（已提交一份，方便直接看结果） |
| `author.reference.jsonc` | **全组件参考**（带注释）：clean/stack/punch/keyword/evidence/chart/compare/flow/tags/停顿卡/AI 示意镜的完整写法，抄骨架用 |

## 跑一下

```bash
cd examples
node build-author.mjs
```

会看到：

```
✅ 逐字稿校验通过: 所有镜旁白拼回去与文档原文一字不差 (288 字符)
✅ author.json 已产出: 6 镜
```

**建议试一次破坏性实验**：在 `build-author.mjs` 里给某镜的 `narration` 偷偷改一个字（或在 map 里加一句"顺一下"的润色），重跑——`assertVerbatim` 会打印首个差异位置并 `exit 1`，拒绝产出 author.json。这就是 SKILL.md §0「逐字稿一个字都不许改」在机制上焊死的样子。

## 示例演示了哪些工艺规矩

- **§0 逐字稿保真**：本示例里没有一句手写旁白，全部由 `verbatim-loader` 从 `script.md` 注入；出片侧只维护 `VIS` 一张表（镜 id → 组件与素材）。
- **§1.5 重卡挂长镜**：chart 卡挂在 55 字（≈11.5s）的镜上，不挂 24 字的短镜——重卡（evidence/chart）只挂 ≥8s 的镜。
- **§2.8 stack 是默认花字形态**：开场镜用堆叠花字，词全部来自该镜旁白。
- **§6 第一稿写死三个 true**：`vcDock` / `bedCut` / `sfx`。
- **`footage_url` 必须是数组**（§2 第 4 条的翻车点），每镜 5-6 条本地素材。
