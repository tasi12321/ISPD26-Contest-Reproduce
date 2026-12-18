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
| `make_reference.py` | 產生 `data/reference.csv`（算分用的基準值） |
| `data/reference.csv` | 每個設計的基準：pre_opt 指標、RSZ runtime、基準位移；`source` 欄標明來源。不在 repo 裡，需先用 `make_reference.py` 產生 |
| `data/preopt.csv`, `data/baseline.csv` | 本機量測的 pre_opt 與 RSZ baseline 指標 |
| `data/leaderboard_final.csv` | README 三隊公開數據 |

## 常用指令（在 repo 根目錄）

```sh
# RSZ baseline（輸出 results/baseline/<design>/out/<design>_baseline.{def,v}）
repro/docker.sh repro/run_flow.sh baseline aes_cipher_top results/baseline/aes_cipher_top

# 評估自己的解，最後的參數是工具本身的 runtime（秒）
repro/evaluate_solution.sh ariane_v2 my.def my.v results/mytool/ariane_v2 812

# 第一次算分前，先產生基準表 repro/data/reference.csv（二選一）
python3 repro/make_reference.py path/to/Baseline.xlsx         # 主辦單位的評分表（建議）
python3 repro/make_reference.py path/to/cal_total_score.py    # 參賽隊伍的腳本

# 算分
python3 repro/score.py collect results/mytool -o mytool.csv
python3 repro/score.py score mytool.csv              # 預設 --ref repro/data/reference.csv
```

## 算分與已知差異

基準值放在 `data/reference.csv`，由 `make_reference.py` 產生，優先順序如下：

1. **主辦單位的 Beta 評分表（`source=beta_xlsx`，建議用這個）**：工作表 "Design Metrics" 有：
   - 12 個設計的 pre_opt 指標與基準位移
   - RSZ 的 tool/flow runtime
   - 主辦單位算出的每個設計 RSZ 分數（`rsz_score` 欄）

   設計名稱是比賽的命名。xlsx 檔和導出的 `reference.csv` 都不放進 repo。
2. **參賽隊伍的腳本**（`source=contest*`）：[ISPD26/ISPD26-Contest](https://github.com/ISPD26/ISPD26-Contest) 的
   `solution/test/cal_total_score.py`。
   - main 分支有 8 個公開設計；開發分支加上了 h1/h2。
   - h1/h2 的 RSZ runtime 在腳本中不對，改用 `RUNTIME_FIT`（從排行榜反推的值）。
   - 反推值和 Beta 評分表的實際值相差 ≤ 3%。

公式的權重同 PDF 3.3 節，形式則依排行榜修正（見下方第 3 點）。用 Beta 評分表當基準時：

- **RSZ**：12 個設計逐一和主辦單位的 RSZ 分數比對，差距都 ≤ 0.002；總分 1107.5507，官方 1107.5531。
  - 本機 RSZ 跑出的 TNS、功耗和評分表完全相同。
  - ariane 差 0.002，是因為本機 cap 0.01、評分表 0.0。
  - 評分表裡 RSZ 的位移記為 0，`calibrate.py` 照做。
- **三隊公開分數**：36 列誤差 RMS 0.003 分，最大 0.02，只剩四捨五入。

比對中的發現：

1. **README 的 h1 / h2 標籤是反的（ariane 與 bsg_chip 都是）**：排行榜的 `ariane_h1` 對應
   `Benchmarks/ariane_h2`（TCP_850），`bsg_chip_h1` 對應 `Benchmarks/bsg_chip_h2`（TCP_1250），
   反之亦然。交換後誤差從 7–22 分降到 < 1。develop 分支的腳本也是用比賽的名稱，
   它的 `ariane_h1` 的 TNS0 −45407.98 就是 `Benchmarks/ariane_h2`。對照表放在
   `score.py` 的 `CONTEST_TO_BENCH`；`make_reference.py` 會用本機 pre_opt TNS 檢查對應是否正確。
2. **aes_cipher_top_v2、jpeg_encoder_v2 的基準和本機量測不同**：
   - 本機 aes_cipher_top_v2：TNS −226.54、dyn power 231.9 mW
   - 腳本 aes_cipher_top_v2：TNS −109.51、dyn power 305.9 mW
   - 這兩個設計的原始輸入本身就不合法：已有 355 / 478 個邏輯 cell 放在 soft blockage 內
     （DPL-0012），`evaluation.tcl` 會直接中止。`run_flow.sh preopt` 只對這個情況發出警告並繼續。
     官方基準應該是另外產生的。
   - 腳本基準的 overflow 是 0.01、fanout 是 0.01，所以 overflow 為 0 的解會多拿 +2 分、
     fanout 項 −1。
3. **位移懲罰：基準位移為 0 時是 0.5 × D**：腳本的分母是 D0 + 1e-8，D0 = 0 時每 µm 會扣約
   5e7 分，但公開分數沒有這樣扣。三隊在 8 個公開設計上的誤差，原本都剛好是 −0.5 × D（D 以 µm 計），
   Team33 的位移較大（0.3～0.6 µm），所以原本固定少 0.15～0.3 分。改成 D0 = 0 時扣 0.5 × D、
   D0 > 0 時照腳本 0.5 × (D − D0) / D0 之後，24 列全部吻合。
4. **overflow / ERC 違規在基準為 0 時懲罰極大**：一樣因為分母是 1e-8，照腳本保留。
5. **runtime**：本機比官方機器快（各設計 1.0～2.35 倍不等）。用本機時間算分會多拿一點 R 分，
   RSZ 在本機約 +0.3 分。
6. 不合法或不等價的解在這裡算 0 分；比賽實際用的是「所有隊伍最差分數 × 1.01」，
   需要其他隊伍的結果才能算。
