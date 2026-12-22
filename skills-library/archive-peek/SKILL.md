---
name: archive-peek
description: 找真实历史影像时先用这个。在互联网档案馆搜片，不下载整片就能看带时间的目录图，再远程剪出要的几秒并自动写好出处。
---
# 真实老影像：搜、看目录、剪几秒

```bash
python3 -I ia_peek.py find '"stock exchange" OR ticker' --trusted --from 1925 --to 1965
python3 -I ia_peek.py sheet gov.archives.arc.13214 目录.jpg --n 24
python3 -I ia_peek.py cut   gov.archives.arc.13214 107 4 签字.mp4      # 旁边生成 .source.json
```
实测：看一部 10–17 分钟的片子目录十几到几十秒，剪 4 秒约 10 秒，不用下 700MB 原片。剪的时候自动选画质最好的文件。

## 找片顺序
1. 先 `--trusted`（美国国家档案馆、Prelinger、国会听证等）。国会听证常是 CC0，有真人原声。
2. 同一主题换英文说法、换年代再搜；中国题材试 Peking / Canton / Shanghai / Peiping，加 `--from --to`。
3. 照片和更多馆藏用 `archive-filmmaker`（17 个馆，自带许可登记）或 `archival-short-films`（35 个来源）的检索脚本。
4. 只有照片就用 `photo-25d` 做成有层次的镜头。

## 必须看的坑
- **许可是上传者自己填的**：「许可未标」要打开详情页核实，核实不了就不用。片头若写着 copyright，即使标了公有领域也要再查。
- **编号带 vwr 或标题带 5 位数字的多是 PeriscopeFilm**，画面烧着水印，不能用（脚本会提醒）。
- 电视新闻（CSPAN、CNN、ALJAZ 开头的编号）只供检索，不是可用素材。
- 在世的中国企业家，这些馆里基本没有。要去公司公告、官方发布会、新闻机构开放图库、本人公开账号找，并确认能不能用；缺画面时用同年代同地点的真实影像，片中写清「资料画面」，不能冒充本人。
- 维基共享对云端限速很严（429）。按它返回的等待秒数来，别连着请求；被限就换来源。
- 老片 640×480，竖屏裁切会放大约 4 倍：选主体大的近景，压点颗粒，或做成放映机小画幅。
