// ─────────────────────────────────────────────────────────────────────────────
// 逐字稿加载器 —— 把上游定稿的逐字稿 md 变成分镜, 并用断言保证「一个字都没改」
//
// 用法: 抄进项目的 build-author.mjs, 改 DOC / SEC_HEAD / SEC_END 三个常量即可。
// 设计要点(因整篇重写逐字稿翻车后立):
//   ① author 里**不许再有手写的 narration 字段** —— 没有可编辑的地方就不会手滑;
//   ② 旁白全部由本文件从 md 读出来, 出片侧只维护 CUE / VIS / Q 三张表(组件卡与检索词);
//   ③ 最后跑 assertVerbatim(), 拼回去与原文不一致就 exit 1, 拒绝产出 author.json。
// ─────────────────────────────────────────────────────────────────────────────
import { readFileSync } from 'node:fs'

/**
 * 从逐字稿文档里抽出某个选题的正文段落。
 * @param {string} docPath  逐字稿 md 的绝对路径
 * @param {string} secHead  选题起始标记, 如 '### 选题 3'
 * @param {string} secEnd   选题结束标记, 如 '**【注释】**'
 * @returns {{sections: {head:string, paras:string[]}[], text: string}}
 */
export function loadScript(docPath, secHead, secEnd = '**【注释】**') {
  const raw = readFileSync(docPath, 'utf8')
  const a = raw.indexOf(secHead)
  const b = raw.indexOf(secEnd, a)
  if (a < 0 || b < 0) throw new Error(`在文档里找不到 ${secHead} 的正文`)
  const sections = []
  let cur = null, started = false
  for (const line of raw.slice(a, b).split('\n')) {
    const t = line.trim()
    // 小节标题形如 【开场钩子 · 约30秒】
    if (t.startsWith('【') && t.endsWith('】')) { started = true; cur = { head: t, paras: [] }; sections.push(cur); continue }
    // 跳过: 小节标题之前的选题理由/核心来源、分隔线、**加粗行**(注释/元信息)
    if (!started || !t || t.startsWith('---') || t.startsWith('**')) continue
    cur.paras.push(t)
  }
  return { sections, text: sections.flatMap(s => s.paras).join('') }
}

/**
 * 按句读切分。⚠️句末标点后若紧跟收尾引号/括号要一并吸收,
 * 否则「…全归零。"」会掉出一个孤立的 " 成为单独一镜。
 */
export function splitSentences(p) {
  const out = []
  let buf = ''
  for (let i = 0; i < p.length; i++) {
    buf += p[i]
    if ('。？！'.includes(p[i])) {
      while (i + 1 < p.length && '”"』」）)'.includes(p[i + 1])) buf += p[++i]
      out.push(buf); buf = ''
    }
  }
  if (buf) out.push(buf)
  return out
}

/**
 * 把段落攒成镜: 累到 target 字成一镜, 段落边界强制断。
 * **只在句子之间切, 绝不切开一个句子** —— 切开会让 TTS 在句中停顿。
 * @returns {{id:string, step:number, n:string}[]}
 */
export function toScenes(sections, { target = 45 } = {}) {
  const out = []
  sections.forEach((sec, si) => {
    for (const para of sec.paras) {
      const ss = splitSentences(para)
      let acc = ''
      ss.forEach((s, k) => {
        acc += s
        if (acc.length >= target || k === ss.length - 1) { out.push({ step: si + 1, n: acc }); acc = '' }
      })
    }
  })
  out.forEach((s, i) => { s.id = 's' + String(i + 1).padStart(2, '0') })
  return out
}

/**
 * 🔴 最后这道闸: 所有镜的旁白拼回去必须与原文一字不差, 否则直接 exit 1。
 * 静音停顿镜(narration:'')不影响拼接结果, 可以放心插。
 */
export function assertVerbatim(scenes, docText) {
  const rebuilt = scenes.map(s => s.narration).join('')
  if (rebuilt === docText) {
    console.log(`✅ 逐字稿校验通过: 所有镜旁白拼回去与文档原文一字不差 (${docText.length} 字符)`)
    return
  }
  const k = [...docText].findIndex((c, i) => c !== rebuilt[i])
  console.error('🔴 逐字稿校验失败! 首个差异在第', k, '字')
  console.error('   文档:', docText.slice(Math.max(0, k - 30), k + 30))
  console.error('   拼回:', rebuilt.slice(Math.max(0, k - 30), k + 30))
  process.exit(1)
}
