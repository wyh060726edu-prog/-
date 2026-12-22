// ─────────────────────────────────────────────────────────────────────────────
// 示例 build-author —— SKILL.md §0 逐字稿保真机制的最小可跑演示
//
//   node build-author.mjs        # 在 examples/ 目录下运行, 产出 author.json
//
// 演示三件事:
//   ① 旁白全部由 verbatim-loader 从 script.md 读出来, 本文件里没有一句手写旁白;
//   ② 出片侧只维护 VIS 一张表(每镜配什么组件/素材), 想给哪镜配卡就按镜 id 挂;
//   ③ 收尾 assertVerbatim(): 所有镜旁白拼回去 !== 原文就 exit 1, 拒绝产出 author.json。
//      (可以试试在下面偷偷改一个字, 看它怎么拦你。)
// ─────────────────────────────────────────────────────────────────────────────
import { writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { loadScript, toScenes, assertVerbatim } from '../verbatim-loader.mjs'

const DIR = dirname(fileURLToPath(import.meta.url))
const DOC = join(DIR, 'script.md')

// ① 读逐字稿 + 按句读切镜(累到 ~45 字成一镜, 绝不切开一个句子)
const { sections, text } = loadScript(DOC, '### 选题 1')
const scenes = toScenes(sections, { target: 45 })

// ② 出片侧唯一要维护的表: 镜 id → 组件与素材(旁白之外的一切)。
//    没配的镜落默认 clean 镜。footage_url 一律指向本地素材库的绝对路径(见 SKILL.md §2)。
const FOOTAGE = (n) => Array.from({ length: n }, (_, i) => `/path/to/assets/vsrc/DEMO-${i + 1}.mp4`)
const VIS = {
  // 开场镜: stack 堆叠花字(SKILL.md §2.8 默认形态) —— 词只许来自该镜旁白
  s01: {
    type: 'clean',
    stack: [['一杯二十块的奶茶'], ['原料成本', '*只有四块五*'], ['赚走差价的', '!不是奶茶店!']],
    footage_url: FOOTAGE(6),
  },
  // 数据镜: slice 账本条(§1.5 B) —— 卡上的数字全部是旁白里已有的说法。
  // 挂在 55 字(≈11.5s)的 s02 而不是 24 字的 s03: 重卡(evidence/chart)只挂 ≥8s 的镜(§1.5 A)。
  s02: {
    type: 'chart', mode: 'slice',
    cardTitle: '二十块里的原料钱',
    total: { disp: '20元', sub: '一杯售价' },
    slice: { frac: 0.225, disp: '4.5元', sub: '原料+包材' },
    rest: '15.5元 与原料无关',
    footage_url: FOOTAGE(2),
  },
  // 大字镜: keyword(每行 ≤6-7 字 ≤2 行)
  s05: { type: 'keyword', heading: '落袋\n*不到两块*', en: 'THE REAL MARGIN', footage_url: FOOTAGE(5) },
}

// ③ 组装 author 骨架(完整字段见 SKILL.md §3 与 author.reference.jsonc)
const author = {
  account: 'demo',
  theme: 'gold',
  shotlist: {
    title: '一杯奶茶的成本账',
    vcDock: true, bedCut: true, sfx: true,          // 第一稿就写死的三个 true(§6)
    headline: '20块的奶茶\n*成本4块5*',
    steps: ['开场', '原料账', '谁在赚', '收口'],
    source: '资料来源: 演示虚构数据',
    disclaimer: '本片数据为演示虚构, 不构成任何事实陈述',
    followAt: 'end',
  },
  scenes: scenes.map((s) => ({
    id: s.id,
    step: s.step,
    narration: s.n,                                  // ← 唯一来源: 逐字稿。没有手写旁白的地方。
    visual: VIS[s.id] ?? { type: 'clean', footage_url: FOOTAGE(5) },
  })),
  publish: {
    short_title: '奶茶成本账(演示)',
    description: '演示项目, 数据虚构。',
  },
}

// ④ 最后一道闸: 拼回去必须与原文一字不差, 否则 exit 1
assertVerbatim(author.scenes, text)

writeFileSync(join(DIR, 'author.json'), JSON.stringify(author, null, 2))
console.log(`✅ author.json 已产出: ${author.scenes.length} 镜`)
