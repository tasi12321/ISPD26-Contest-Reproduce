# ISPD26 重現工具

在 `udxs/ispd26:v4` 容器內，用原本的 upstream Tcl 腳本（未修改）跑 12 個 benchmark 的
RSZ baseline、評估、等價檢查與算分。

## 前置

- Docker image `udxs/ispd26:v4`
- `Benchmarks/` 從 <https://vlsicad.ucsd.edu/ISPD26-Contest/ispd26.html> 下載後驗證：
  `sha256sum -c Benchmarks/SHA256SUMS`
- 記憶體：bsg_chip* 峰值 15–44 GB（bsg_chip 最高 44.4 GB），64 GB 機器上一次只跑一個。

## 檔案

| 檔案 | 用途 |
|---|---|
| `designs.tsv` | 12 個設計 → family（決定 `scripts/<family>/lib_setup.tcl`）、TCP/UTIL 資料夾、分數倍率 |
| `docker.sh` | 以目前使用者身分在容器內執行指令，repo 掛載在同一路徑 |
| `run_flow.sh` | 單一設計：`baseline` / `eval` / `preopt` / `extract` |
| `run_all.sh` | 多個設計平行跑 baseline 或 preopt |
| `evaluate_solution.sh` | 評估一份解：evaluation.tcl + 等價檢查 + 記錄 tool runtime |
| `equiv_check.sh` | 等價檢查；h1/h2 沒附 node/nets.csv，會自動從 contest.def 產生 |
| `displacement.py` | 平均位移（µm），定義同 `netlist_equiv_check.py` 的 Average movement |
| `score.py` | `collect`（run 目錄 → 指標表）與 `score`（指標表 → 分數） |
| `calibrate.py` | 用 README 公開排行榜檢查算分公式 |
| `data/preopt.csv`, `data/baseline.csv` | 本機量測的 pre_opt 與 RSZ baseline 指標 |
| `data/leaderboard_final.csv` | README 三隊公開數據 |

## 常用指令（在 repo 根目錄）

```sh
# RSZ baseline（輸出 results/baseline/<design>/out/<design>_baseline.{def,v}）
repro/docker.sh repro/run_flow.sh baseline aes_cipher_top results/baseline/aes_cipher_top

# 評估自己的解，最後的參數是工具本身的 runtime（秒）
repro/evaluate_solution.sh ariane_v2 my.def my.v results/mytool/ariane_v2 812

# 算分
python3 repro/score.py collect results/mytool -o mytool.csv
python3 repro/score.py score mytool.csv              # 預設 --profile leaderboard
python3 repro/score.py score mytool.csv --profile pdf
```

## 算分與已知差異

公式與權重照 PDF 3.3 節。以 `calibrate.py` 對 README 的 36 列公開數據比對後的發現：

1. **README 的 h1 / h2 標籤是反的（ariane 與 bsg_chip 都是）**：排行榜的 `ariane_h1` 對應
   `Benchmarks/ariane_h2`（TCP_850），`bsg_chip_h1` 對應 `Benchmarks/bsg_chip_h2`（TCP_1250），
   反之亦然。交換後誤差從 7–22 分降到 < 1。`calibrate.py` 的 `LABEL_MAP` 已處理。
2. **位移懲罰沒有出現在公開分數裡**：照 PDF 線性公式，Team33（位移約 0.5 µm）會被多扣
   2–16 分。PDF 第 2 節說「超過門檻」才懲罰，所有公開隊伍的位移都 ≤ 0.66 µm，
   所以 `leaderboard` profile 設 `w_dis = 0`。
3. **runtime 基準**：官方機器的 RSZ runtime 約是本機量測值的 1.30 倍（tool）、
   1.25 倍（flow）。本機量測是 6 個工作同時跑，換機器或單獨重跑需要重新校正。
4. 這樣設定後，36 列公開分數扣掉 aes_cipher_top_v2 的 33 列誤差 RMS 0.47 分
   （非 bsg 0.35、bsg 0.62）。bsg 的誤差全為正（+0.2～+1.4），可能是 bsg 是單獨跑、
   runtime 比例和其他設計不同。無法解釋的是 aes_cipher_top_v2（Team31 −3.5、Team33 −6.8）。
5. **aes_cipher_top_v2、jpeg_encoder_v2 的原始輸入本身就不合法**：已有 355 / 478 個邏輯
   cell 放在 soft blockage 內（DPL-0012），`evaluation.tcl` 會直接中止。所以
   `run_flow.sh preopt` 只對這個情況發出警告並繼續，用來取得 pre_opt 指標。
6. 不合法或不等價的解在這裡算 0 分；比賽實際用的是「所有隊伍最差分數 × 1.01」，
   需要其他隊伍的結果才能算。
7. **RSZ 自己的總分對不上**：本機 RSZ 12 個設計總分 1072.99，README 公布 1107.55（差 34.56，3.1%）。
   8 個非 bsg 設計合計 634.56，所以差距全部在 4 個 bsg（本機 ×1.5 後 438.44，推算官方約 473）。
   README 只公布總分，無法定位是哪個設計。各隊伍的列只用到 pre_opt 指標與 RSZ runtime，
   所以算分公式本身仍成立；差異應該來自官方 RSZ 在 bsg 上的 TNS / power 結果比本機好。
