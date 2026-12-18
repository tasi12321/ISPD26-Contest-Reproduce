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
| `data/reference.csv` | 每個設計的基準：pre_opt 指標、RSZ runtime、基準位移；`source` 欄標明來源 |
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
python3 repro/score.py score mytool.csv              # 預設 --ref repro/data/reference.csv

# 重新產生基準表（cal_total_score.py 來自 github.com/ISPD26/ISPD26-Contest
# 開發分支的 solution/test/，含 h1/h2）
python3 repro/make_reference.py path/to/cal_total_score.py
```

## 算分與已知差異

公式以 [ISPD26/ISPD26-Contest](https://github.com/ISPD26/ISPD26-Contest) 的
`solution/test/cal_total_score.py` 為起點，權重同 PDF 3.3 節。注意這是參賽隊伍寫的腳本，不是主辦單位的；
和公開排行榜對不上的地方已依排行榜修正（見下方第 3 點）。基準值放在 `data/reference.csv`：

- 8 個公開設計（`source=contest`）：用 main 分支（b5ae2c1）腳本的值，包括 pre_opt 指標、
  官方機器的 RSZ runtime，以及基準位移。
- 4 個 h1/h2 設計（`source=contest+runtime_fit`）：pre_opt 指標用 開發分支
  （b7fbb9f）的腳本。該腳本的 tool runtime 是 0（直接用會除以零），flow runtime 也和排行榜
  對不上，所以兩個 RSZ runtime 都改用 `calibrate.py --fit-runtime` 從三隊公開分數反推的值
  （`make_reference.py` 的 `RUNTIME_FIT`）。用同樣方法反推 8 個公開設計，能還原腳本中的
  runtime（誤差 ≤ 4%），所以這個方法可信。
- 腳本裡完全沒有的設計會標 `source=measured`，用本機量測值。

以 `calibrate.py` 對 README 的 36 列公開數據比對：

- 36 列誤差 RMS 0.004 分，最大 0.02，只剩四捨五入。
- RSZ 自己的總分是 1106.64，README 公布 1107.55，差 0.91。RSZ 的 runtime 項依定義是 0，
  所以這個差距不是 runtime 造成的。位移只佔 −0.17，而且方向相反。剩下的應該是本機 RSZ 跑出的
  TNS / power 和官方那次不同。README 只公布總分，無法再細分。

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
