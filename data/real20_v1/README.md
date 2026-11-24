# real20_v1：实拍底图 + 合成退化（补充实验数据）

这批数据的准确描述是**实拍底图 + 合成退化**。20 张手机实拍的英文印刷书页作为底图，每张配有人工转录的 TXT；在底图上用程序加入 13 种退化，再加上原图本身，每张底图共 14 个条件。退化不是相机实拍出来的，不能当作「真实低光／阴影／模糊照片」来报告。

> **条件清单尚待全组确认。** 仓库里没有任何文件明确列出「14 种条件」。本数据集采用的是三条分支现有合成实验条件的并集：L1 5 种、S1 3 种、B1 pilot 5 种，再加 1 个共用的 normal（原图），正好 14 个。如果小组的清单不同，改 [configs/real20_conditions_v1.json](../../configs/real20_conditions_v1.json) 后重跑即可，几分钟就能完成。

## 数量

| 项目 | 数量 |
| --- | --- |
| 底图（source） | 20（`real_p01`–`real_p20`，对应输入文件夹 `1`–`20`） |
| 每张底图的条件数 | **14，含原图**（C00 normal = 原图逐字节拷贝） |
| manifest 行数 | 280 = 20 × 14 |
| 新生成的退化图 | 260 = 20 × 13 |
| 图像尺寸 | 全部 2048×1536 RGB，没有缩放、裁剪或旋转 |
| split | 全部为 `unassigned`（这批照片目前没有 split；同一底图的所有变体必须分到同一集合） |

## 目录

```
data/real20_v1/
  manifest.csv          每个（底图, 条件）一行，字段见下
  generation.json       配置全文与 sha256、代码 sha256、环境版本、输入文件 sha256、x-height
  check_report.json     验收结果（数量、可读性、哈希、原图未改动）
  DATA_CHECK.md         数据检查报告与人工核对清单
  previews/real_pNN_preview.jpg   每张底图 14 个条件的对照图（左：整图缩略；右：1:1 文字区域）
  transcript_check/     原图 OCR 与 TXT 的对照（只用于核对转录）
  real_pNN/
    real_pNN.txt                 TXT（与输入逐字节相同）
    real_pNN_normal.png          原图（与输入逐字节相同）
    real_pNN_<condition>.png     13 张退化图
```

输入在仓库根目录的 `ECE253_20_image_transcripts_png/<N>/<N>.png|txt`，生成过程中完全不改动（`check_report.json` 中 `inputs_unchanged: true`）。

## 环境与命令

依赖：共用 conda 环境 `ece253-ocr`（`environment.yml`）。生成只需要 numpy 和 Pillow，不需要 OpenCV 或 scipy。

```bash
conda activate ece253-ocr
python -m ocr253.real_degrade generate --out data/real20_v1 --workers 6   # 约 3.5 分钟（M1，6 进程）
python -m ocr253.real_degrade preview  --out data/real20_v1
python -m ocr253.real_degrade check    --out data/real20_v1                # 写 check_report.json
# 只重跑部分底图：--only real_p03,real_p11（结果与全量生成逐字节相同）
```

如果输出目录里已经有 `manifest.csv`，`generate` 会拒绝覆盖。请换一个 `--out`，或者加 `--overwrite`。

**接入现有实验**：`manifest.csv` 与 `ocr253.run` 的 manifest 格式兼容，`image_path` 和 `transcript_path` 都是相对 manifest 所在目录的路径；`psf` 列可供 `wiener_known_psf` 一类方法读取。

```bash
python -m ocr253.run --manifest data/real20_v1/manifest.csv --methods-config configs/<你的配置>.json --out results/<run名>
# 只跑部分条件：--only real_p01_dim,real_p01_mild_shadow,...
```

## 条件定义（[configs/real20_conditions_v1.json](../../configs/real20_conditions_v1.json)）

所有退化都作用在未改动的原图上，算子按表中顺序执行，最后四舍五入并截断成 uint8 PNG。像素值直接使用 8-bit RGB，不做 sRGB 线性化，与三个合成生成器的做法一致。

| ID | 名称 | 来源 | 算子顺序与参数（实际使用值） |
| --- | --- | --- | --- |
| C00 | normal | L1/S1 `normal`、B1 `clear` | 不处理，逐字节拷贝原图 |
| C01 | dim | L1 `lowlight_synth.py` | `l1_capture`：gain 0.20 → Poisson(×4000)/4000 → 读出噪声 σ 2/255 |
| C02 | very_dim | L1 | gain 0.06，读出噪声 σ 3 |
| C03 | dim_high_noise | L1 | gain 0.20，读出噪声 σ 8 |
| C04 | very_dim_high_noise | L1 | gain 0.06，读出噪声 σ 6 |
| C05 | dim_shadow | L1 | 阴影 ×(1 − 0.55·shape_L1) 与 gain 0.20 同时相乘 → Poisson → 读出噪声 σ 2 |
| C06 | mild_shadow | S1 `shadow_synth.py` | `s1_shadow` 强度 0.35 → 高斯噪声 σ 1.5 |
| C07 | strong_shadow | S1 | `s1_shadow` 强度 0.78 → 高斯噪声 σ 1.5 |
| C08 | shadow_defocus | S1 | `s1_shadow` 强度 0.65 → 圆盘失焦 r = **3.8055** px → 高斯噪声 σ 1.5 |
| C09 | defocus_r3 | B1 pilot_v1 | 圆盘失焦 r = **4.0434** px → 高斯噪声 σ 2 |
| C10 | defocus_r5 | B1 | 圆盘失焦 r = **6.739** px → 高斯噪声 σ 2 |
| C11 | motion_l15_a0 | B1 | 线性运动 L = **20.217** px、0° → 高斯噪声 σ 2 |
| C12 | motion_l15_a45 | B1 | 线性运动 L = **20.217** px、45° → 高斯噪声 σ 2 |
| C13 | defocus_r5_noise6 | B1 | 圆盘失焦 r = **6.739** px → 高斯噪声 σ 6 |

- **阴影形状**与原生成器完全相同。L1 是横向 sigmoid：`1/(1+exp((x−cx)/0.08))`，cx ~ U(0.35, 0.65)。S1 是旋转半平面 sigmoid（宽 0.045）加椭圆遮挡，cx、cy ~ U(0.35, 0.65)，角度 ~ U(−0.7, 0.7)，RGB 衰减系数 [1.0, 0.95, 0.87]。每张底图的阴影几何由该底图专属的种子决定，同一张图上同一类阴影共用一套几何。实际的 cx、cy 和角度记录在 manifest 的 `shadow` 列。
- **模糊尺寸按文字尺度换算。** B1 的 PSF 原本是为 Times 48 px 参考页设定的，那一页的 x-height 是 23 px；这 20 张照片的 x-height 中位数是 31 px（`ocr253/textscale.py`）。因此所有 PSF 尺寸都乘以**统一的因子 1.3478 = 31/23**，让模糊相对于文字的严重程度保持一致。S1 的失焦半径按它自己的规则 2·字号/34 先换算到 48 px 参考字号（2.8235 px），再乘同一个因子。阴影、增益和噪声与尺度无关，不做换算。每张照片实测的 x-height（29–34 px）记录在 manifest 里。
- **种子**：`seed = sha256("20261123|<source_id>|<condition_id>|<用途>")` 取前 16 位十六进制数，再 mod 2^63。只由主种子、底图 ID 和条件 ID 决定，与文件遍历顺序和并行进程数无关。

## manifest.csv 字段

`image_id`、`page_id`/`source_id`（`real_pNN`）、`original_id`（输入文件夹名）、`condition_id`、`condition`、`origin`（条件来源）、`is_original`、`source`（`real_base+synthetic_degradation`）、`split`、`image_path`、`transcript_path`、`input_image_path`、`input_transcript_path`、`crop`（空）、`psf`（换算后的 PSF，JSON）、`shadow`（阴影几何与强度，JSON）、`ops`（实际执行的算子与参数，JSON）、`seed`、`geometry_seed`、`text_scale`、`xheight_px`（该底图实测值）、`width`、`height`、`mean_gray`、`p05_gray`、`p95_gray`、`clip_low_frac`、`clip_high_frac`、`image_sha256`。

## 使用限制

- **原图不是理想的无退化参考。** 有透印、页边残行、局部阴影、5 号和 6 号的桌面背景、1 号的页面弯曲，以及手机的锐化和降噪痕迹，详见 [DATA_CHECK.md](DATA_CHECK.md)。退化是叠加在这些已有缺陷之上的。
- L1 的增益和泊松噪声作用在手机已经处理过的 sRGB 值上，不是相机原始数据；模糊叠加在原图已有的轻微模糊之上；阴影是合成的平滑场。退化之后没有再模拟 JPEG 或 ISP。
- very_dim 两档的平均亮度只有约 10/255，有 3–9% 的像素被截断为 0。这是条件定义本身决定的，不是生成错误。
- 有 12 处 TXT 混用了直引号和弯引号，详见 DATA_CHECK.md。评分不折叠引号，所以每处会算 1 个字符的错误。
- 退化强度沿用各分支已有的定义，**没有**根据 OCR 分数做任何挑选或调整。
