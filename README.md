# 資安內容經營平台

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![Last commit](https://img.shields.io/github/last-commit/YJP-Pan/AI-Generated-Articles)

給品牌用的資安內容產製系統：從熱門時事找選題、產出有品牌人格的文章、輸出可直接發布的網站 HTML。
情報收集是選題的**素材來源**，不是產品主體。

前後端分離：**FastAPI（Python）+ React（TypeScript）**。

```
                      ┌─ 時事（情報收集 → 趨勢評分 → 轉成有角度的選題）
品牌設定 ─→ 選題庫 ←──┤
   │                  └─ 自訂（自己出題）
   │                        │
   └────────────────────────┴─→ 內容行事曆 → AI Writer → SEO/GEO → 網站 HTML
```

**排程只負責找題。** 產文與發布一律手動觸發 —— 不會有東西在背後自己寫、自己發出去。

**品牌設定會進到 Writer 的 system prompt。** 沒設定的話，AI 產出的文章會正確、
完整、但沒有人格 —— 讀者記不住是誰寫的。

---

## 快速開始

需要 Python 3.12+ 與 Node 20+。

### 1. 後端

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # 填入 AI_PROVIDER 對應的金鑰（沒填也能跑，見下方）
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

首次啟動只會建表。**不會建立任何情報來源、渠道、排程或品牌設定** —— 那些是你的判斷，
系統不替你決定。開 UI 後到「設定頁」從目錄挑要用的。

### 2. 前端

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

前端只認 `/api`，實際後端位址由 Vite proxy 決定（預設 `http://127.0.0.1:8000`，
可用 `VITE_API_TARGET` 覆寫），所以主機位址不會寫死在程式碼裡。

### 讓內網其他機器連進來

兩個服務都要綁到所有介面，只綁 localhost 的話別台機器連不到：

```bash
# 後端
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 前端
npm run dev -- --host          # 或直接 npx vite --host
```

vite 啟動後會印出 `Network: http://<你的內網IP>:5173/`，其他機器開那個網址即可。
API 走同源的 vite proxy，所以不需要額外設定。

`CORS_ALLOW_PRIVATE_NETWORK=true`（預設）會放行 10/8、172.16/12、192.168/16 三個
私有網段的任意連接埠，公網位址一律擋下。

> **這個 API 沒有身分驗證。** 綁到 `0.0.0.0` 之後，同網段任何人都能開這個介面、
> 改設定、觸發產文（會消耗 API 額度）。只在你信任的內網這樣做；
> 要放到公開網路必須先加上驗證與反向代理。

### 3. 跑第一輪

**全新安裝是空的**：0 個來源、0 個渠道、0 個排程、品牌未設定。

1. 開 `http://localhost:5173` → **設定頁**，挑要追蹤的情報來源與發布渠道，
   並建立「自動找熱門消息」排程（週期自訂）。每一項都可以隨時移除
2. 到 **品牌** 頁填品牌名稱、定位、專業背景，並挑選目標讀者與內容支柱。
   每一區都有建議範本可一鍵套用再改 —— 但**不會自動套用**
3. 到 **自動化** 頁把排程打開，或按「執行一次」立刻收一輪
4. 到 **選題庫** 按「從熱門時事找題」，把熱度最高的事件轉成有角度的選題
5. 回到 **內容行事曆**，按「自動排入行事曆」排進未來幾週
6. 在選題上按 **產生文章**，完成後檢視 SEO / GEO 與網站 HTML

---

## 搬資料到新主機

`.env`（金鑰）與 `cyber.db`（品牌設定、情報、選題、文章）都不在版控裡，
所以 `git clone` 之後是全新狀態。要把現有資料帶過去用 `./backup.sh`。

```bash
# 舊主機
./backup.sh                      # 產生 backup-YYYYMMDD-HHMMSS.tar.gz
./backup.sh --no-env             # 只要資料庫，不含金鑰

# 傳到新主機（不要用郵件或聊天軟體 —— 裡面有 API 金鑰）
scp backup-*.tar.gz user@newhost:~/AI-Generated-Articles/

# 新主機
./backup.sh restore backup-20260818-183942.tar.gz
```

**幾個實作重點：**

- 資料庫用 SQLite 的 **backup API 取線上快照**，不是直接 `cp`。
  伺服器在跑的時候複製檔案可能拿到寫到一半的狀態，快照則保證一致。
- 備份檔權限是 `600`，且 `backup-*.tar.gz` 已列入 `.gitignore` ——
  它含 `.env`，絕對不能進版控。
- 還原時如果新主機已有資料庫，會先問過再覆蓋，並把舊的存成 `cyber.db.bak`。
- 還原時如果新主機已有 `.env`，**不會覆蓋**，備份裡那份會存成 `.env.from-backup`
  讓你自己比對 —— 兩台的 CORS、資料庫位址等設定通常不該一樣。

---

## 部署到另一台主機

`.env` 與資料庫都不在版控裡，所以新機器是全新狀態：0 個來源、0 個渠道、0 個排程、品牌未設定。

```bash
git clone <repo> && cd AI-Generated\ Articles

# 後端
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # 填入 AI_PROVIDER 對應的金鑰
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 前端（另一個終端機）
cd frontend
npm install
npm run dev -- --host         # 或 npm run build 後用任何靜態伺服器託管 dist/
```

或直接用根目錄的 `./start.sh`，會同時起兩個服務並印出內網網址。

**新機器要做的事：**

1. `backend/.env` 填金鑰 —— **不要從舊機器複製整個 .env 之外的東西**，資料庫要重新開始
2. 到「設定」頁挑情報來源、加發布渠道、建立「自動找熱門消息」排程
3. 到「品牌」頁填定位、語氣、目標讀者、內容支柱

正式環境建議把 `DATABASE_URL` 改成 PostgreSQL（`postgresql+psycopg://…`），SQLite 只適合單機。

> 這個 API **沒有身分驗證**。放到公開網路前必須加上驗證與反向代理，
> 否則任何人都能操作介面並消耗你的 API 額度。

---

## 沒有 API 金鑰也能跑

沒設 `AI_PROVIDER` 對應的金鑰時會自動退回 **Mock Provider**：
整條 pipeline 照跑、資料結構完整、UI 全部可操作，但**文章內容是樣板文字，不是真實研究結果**。
側邊欄與 AI 設定頁都會標示目前處於 Mock 模式。

情報收集本身**不需要任何金鑰** — 所有來源都是公開端點。

---

## 架構

### 後端 `backend/app/`

| 檔案 | 對應規格 | 說明 |
|---|---|---|
| `models.py` | §31 | 14 張表。規格書的 12 張，加上 `brand_profile`（品牌人格）與 `ideas`（選題庫） |
| `services/brand.py` | — | 品牌人格。`brand_brief()` 組出進 Writer system prompt 的說明；`missing_fields()` 回報還缺什麼 |
| `services/suggestions.py` | — | 建議範本（受眾／支柱／語氣／排程／渠道）。唯讀，要主動套用才寫入 |
| `api/setup.py` | — | 設定目錄與狀態。系統不自動建立任何東西，這裡讓使用者挑 |
| `services/ideas.py` | — | 選題庫：時事轉選題、自動排入行事曆 |
| `ai/` | §29 | Provider Adapter。`anthropic_provider.py` 走 streaming + adaptive thinking + structured outputs + refusal fallback；`deepseek_provider.py` 走 OpenAI 相容介面（詳見下方差異）；`mock_provider.py` 為無金鑰時的 fallback |
| `services/collector.py` | §4 | 真實抓取 + Normalize（CVE / vendor / product / keyword 抽取） |
| `services/cluster.py` | §3 | 去重與主題分群（CVE 優先，其次標題 token 重疊） |
| `services/trend.py` | §9 | 四個獨立分數：Hot / Security Impact / Taiwan Relevance / Strategic |
| `services/research.py` | §10–12 | Research Agent → Evidence Pack → Claim Validation |
| `services/writer.py` | §13–15 | Master Article。吃品牌人格與受眾，依文章類型換結構（教學／觀點／案例／比較／清單各有骨架） |
| `services/seo.py` | §16、§18–19 | SEO Pack、JSON-LD、SEO Score |
| `services/geo.py` | §17、§19 | Direct Answer / Entity / Statistics / FAQ、GEO+Evidence+Freshness Score |
| `services/channels.py` | §20–21 | Channel Transformer + Adapter 架構。**只針對已加入的渠道**產生版本 |
| `services/publish_html.py` | §18 | 網站 HTML 產生器：完整頁面或內文片段，含 meta、Article 與 FAQPage JSON-LD |
| `services/pipeline.py` | §13、§24、§40 | 流程編排；Monitor Job 與 Article Job 分離 |
| `scheduler.py` | §22–23 | APScheduler：interval / daily+weekday / cron。自動發布掃描預設不啟動 |
| `services/ai_settings.py` | §28 | AI 設定的單一真相來源：DB 設定必須對現行 provider 有效才採用 |

### 前端 `frontend/src/`

`pages/` 共 13 頁。導覽分兩層 —— 內容經營在前，情報素材收在下面：

**主要**：內容行事曆（首頁）、選題庫、文章、品牌
**素材與設定**：情報主題、發布渠道、自動化、情報來源、設定頁、AI 設定

---

## 不預設任何東西

情報來源、發布渠道、排程、品牌語氣、目標讀者、內容支柱 —— 這些全部**留空**，
由使用者從目錄挑選或自己建立。

理由不是偷懶，是因為預先填好會有反效果：

- **語氣與受眾預設好，人就會直接沿用**，最後產出的是範本的口吻，不是這個品牌的
- **排程預設開啟會直接開始燒 API 費用**
- **來源預設全開會決定了你要追蹤誰**，但那是內容策略的一部分

建議範本放在 `services/suggestions.py`，透過 `/api/setup/suggestions` 提供，
使用者按下「套用」才會寫入資料，套用後仍可任意修改。

品牌未設定不會擋住產文，但文章會沒有人格 —— 首頁與選題庫都會提示還缺什麼。

同理，**排程建立後一律是停用狀態**，什麼時候開始跑由使用者決定。

---

## 網站輸出 HTML

網站渠道會產出**可直接上架的 HTML**，不只是 Markdown。文章頁的「網站 HTML」分頁提供：

| 模式 | 內容 | 用途 |
|---|---|---|
| **完整頁面** | `<head>` meta、Open Graph、Article + FAQPage JSON-LD、內嵌 CSS（比照 lionic.com 文章頁） | 直接上架 |
| **只有內文** | 文章本體 + FAQ + 資料來源 | 貼進既有 CMS |

兩種都可預覽（sandbox iframe）、複製、下載 `.html`。

**FAQ 會同時輸出成可讀內容與 `FAQPage` 結構化資料** —— 只寫在 Markdown 裡，
生成式搜尋引擎抓不到問答對，§17.4 的 GEO 設計等於白做。

---

## 內容模型

| 概念 | 是什麼 | 為什麼要分開 |
|---|---|---|
| **品牌** | 我們是誰、寫給誰、什麼語氣、內容支柱 | Writer 的必要輸入。單列設定表。 |
| **選題（Idea）** | 規劃單位。有標題、**切入角度**、類型、受眾、支柱 | 行事曆排的是選題。「事件」不等於「選題」—— 中間那層角度才是品牌文章與新聞複述的差別。 |
| **情報主題（Topic）** | 收集到的資安事件 | 選題的素材。一個事件可以生出不同角度的選題。 |
| **文章（Article）** | 成稿 | 一個選題可以寫成多篇（不同受眾） |

選題來源只有兩種：`news`（由 Trend Engine 從情報事件轉來）與 `manual`（自己出題）。

### 受眾是每篇文章的屬性

同一個題目寫給不同人是完全不同的文章，所以受眾**每篇各自指定**，不是全域設定。
受眾清單在品牌頁自訂，目前這套設定用的是 Lionic 的四種：

| key | 受眾 | 深度取向 |
|---|---|---|
| `device-maker` | 網通設備商與 OEM/ODM | 技術細節可直接講，但要連到整合成本與產品定位 |
| `telco` | 電信業者與 ISP | 用戶規模與營運角度；技術細節點到為止 |
| `embedded-engineer` | 嵌入式與韌體工程師 | 可深入封包處理、資源佔用、SDK 整合 |
| `enterprise-it` | 企業 IT 與資安負責人 | 以「裝了擋掉什麼、要花多少心力維護」為主軸 |

### 語氣：專業但要看得懂

語氣設定會原樣進到 Writer 的 system prompt。目前這套的核心規則是：

> 專業度來自「說得出依據」，不是來自「用詞艱深」。術語第一次出現時用一句話講清楚，
> 之後直接用。準確優先於簡單，但同樣準確的說法有兩種時，選好懂的那一種。

實際效果是模型會自己寫出「透過 DPI（深度封包檢測）……」這種就地解釋。

---

## 熱門話題 vs. 漏洞登錄

NVD 每天登錄上百筆 CVE、CISA KEV 批次收錄漏洞 —— 那是**資料庫內容**，不是話題。
如果直接照 CVSS 排序，首頁就會變成漏洞清單傾印，而不是「這週資安圈在討論什麼」。

系統用一個明確的分界處理這件事：**有沒有編輯寫過這件事**。

| 來源類型 | Tier | 算不算「有人在討論」 |
|---|---|---|
| NVD、CISA KEV | 1 | ❌ 是資料庫，用於補技術事實 |
| 新聞與研究部落格 | 2–3 | ✅ 有編輯判斷過值得寫 |
| Hacker News | 4 | ✅ 有社群討論量 |

實作上：

- `Topic.editorial_source_count` 只計 Tier 2 以上的來源
- Hot Score 的 Source Count 分項只看編輯型來源 —— 單筆 CVE 登錄拿 0 分
- `is_newsworthy()`：至少一家報導過，**或**已列入 CISA KEV
  （確認遭實際利用的漏洞即使還沒媒體報導也該寫）
- Dashboard 與情報主題頁預設只顯示熱門話題；主題頁可取消勾選看全部
- 排程可用 §26 的分類過濾限定題材（漏洞／勒索軟體／AI 安全／威脅情報／
  資料外洩／供應鏈／惡意程式）

---

## 設計決策

以下幾點**刻意與規格書不同**，理由列在這裡：

| 項目 | 規格書 | 實作 | 為什麼 |
|---|---|---|---|
| 排程器 | Celery Beat | APScheduler（in-process） | V1 不用架 Redis 就能跑。要水平擴充時，把 `scheduler.py` 的 `_execute` 換成推 Celery task 即可，其餘不動 |
| 分群 | pgvector + embedding | CVE 優先 + token 重疊 | 每天數百筆的量級下足夠準，且不需額外基礎設施。表結構已預留，V2 可直接換 |
| 資料庫 | PostgreSQL | 預設 SQLite，可切 PostgreSQL | 開發免安裝；改 `DATABASE_URL` 即可切換 |

其他值得注意的取捨：

- **不預設任何內容。** 見上方專章。範本用「套用」而不是「預設」。
- **渠道轉換只跑已加入的渠道。** 原本寫死四個平台，等於每篇文章都花錢生出你不會用的版本 —— 社群改寫是整條 pipeline 最貴的步驟之一。現在 schema 與 prompt 都依實際渠道動態組出來。
- **自訂來源必須先測試才能加入。** RSS 解析失敗只設 `bozo` 旗標不丟例外，直接加進去會變成一個永遠回 0 筆、卻在列表上顯示「正常」的來源。測試會回報項目數、最新一篇多久前、前三筆標題。
- **技術事實不交給 AI 猜。** CVSS / EPSS / KEV 直接從資料庫讀，以 prompt 傳入並要求模型不得改動。AI 只負責整理敘事與標註證據類型。
- **社群訊號只用來測熱度。** Hacker News 的資料進 `hot_score`，不會被當成技術事實寫進文章。
- **受眾是每篇文章的屬性，不是全域設定。** 同一個題目寫給設備商和寫給電信業者是兩篇不同的文章，深度、術語、關注點都不同。
- **沒有對應事件的文章不做事實查核。** 手動選題沒有 Evidence Pack 可綁，計算「主張是否綁定一手證據」沒有意義，會讓它永遠卡在待審核。Writer 改用 `NO_EVIDENCE_RULES`：只講有把握的通用事實，不得編造 CVE 編號或觀測數據。
- **只做熱門時事。** 常青內容（依內容支柱生成的教學／比較／清單）已整個移除 —— 包含生成程式、`news_ratio` 比例設定與相關排程邏輯。
- **排程只找題，不產文也不發布。** 自動產文會直接燒 API 費用，自動發布會讓內容在無人確認下送出去。兩者都改成手動觸發，`AUTO_PUBLISH_ENABLED` 預設 `false`。
- **設定頁的每個動作都能反悔。** 加錯來源／渠道／排程都能移除。刪來源會連帶清掉它的原始情報，但**不刪 Topic** —— 事件是多個來源共同構成的，刪一個來源不代表那件事沒發生過。刪渠道若已有發布紀錄會擋下，建議改成停用。
- **來源健康度不只看有沒有拋錯。** `empty`（連得上但 0 筆）與 `stale`（太久沒收集）都不會拋錯，卻是最容易讓人放心到出事的狀態。
- **模型清單由後端依 provider 供給。** 前端硬寫型號的話，換 provider 後選單還列著上一家的，存下去就是一次 404。
- **UTC 時區在型別層統一處理。** SQLite 不存時區，讀回來是 naive datetime，跟 `utcnow()` 一比就爆 —— 而且只在 SQLite 開發環境出現，PostgreSQL 不會，很容易漏掉。用 `UTCDateTime` TypeDecorator 一次解決，不在每個比較點各自補 `tzinfo`。
- **分群寧可保守。** 只有共用 CVE 才精確合併，其餘要標題夠像；光是同樣提到 Microsoft 不算同一件事。合併不足只是熱度分數偏低，合併過頭會把不相關事件黏在一起，然後生出胡說八道的文章。
- **RSS 用 httpx 抓再交給 feedparser 解析。** feedparser 自行抓取會走 urllib（無 certifi）而 SSL 失敗，且失敗時只設 `bozo` 旗標不丟例外 —— 那會讓來源在 UI 上顯示「正常」卻永遠 0 筆。
- **來源回看窗依發文頻率調整。** 日報型媒體每天更新，研究型部落格可能一個月一篇；用同一個窗會讓最有價值的深度分析永遠收不到（見 `MIN_LOOKBACK_HOURS`）。
- **未串接的渠道回報失敗，不假裝成功。** `UnconfiguredAdapter` 明確回傳「待手動發布」，避免使用者誤以為已經發出去。
- **文章內容不用 `dangerouslySetInnerHTML`。** 內文是模型生成的，直接塞 HTML 等於開 XSS 破口；`lib/markdown.tsx` 轉成 React 元素。
- **分數條一律標數字。** aqua / yellow 在白底上對比低於 3:1，依可及性規範必須有可見標籤，不能只靠顏色。
- **只有淺色，沒有深色模式。** 產出的文章要上架到只有淺色的 lionic.com，後台跟著統一比較不會有落差；也少維護一套色票。

---

## 情報來源

23 個來源目錄，全部免金鑰。Tier 決定它在 Evidence 中的角色，也決定它算不算「有人在討論」。

| Tier | 用途 | 來源 |
|---|---|---|
| 1 技術證據 | 判定 CVE 是否存在、CVSS、修補、實際利用 | CISA KEV、NVD（僅 CVSS ≥ 9.0） |
| 2 研究與量化數據 | 可引用的統計與觀測數字 | Check Point Research、Securelist、Recorded Future、CrowdStrike、Cloudflare、JPCERT/CC、SANS ISC、Schneier |
| 3 威脅情報／新聞 | 熱門話題的主力 | The Hacker News、Dark Reading、SecurityWeek、The Record、Krebs、Unit 42、Cisco Talos、Microsoft、Project Zero、ESET、Rapid7、Qualys |
| 4 社群訊號 | 只用來測熱度，不當技術事實 | Hacker News |

Tier 2 是「有自家觀測數據」的來源 —— 季報、年度報告、遙測統計。寫品牌文章最需要
這種可引用的數字，而不是又一篇新聞轉述。

### 回看窗要跟著發文頻率走

研究型來源是週更或月更，用同一個 24 小時窗口去抓永遠是 0 筆。
`MIN_LOOKBACK_HOURS` 對每個來源設了各自的窗口，數值取自實測發文間隔：

| 來源 | 實測最新一篇 | 設定回看窗 |
|---|---|---|
| SANS ISC | 11 小時前 | 168 小時 |
| Qualys / ESET | 約 107 小時前 | 336 小時 |
| Check Point Research | 96 小時前 | 336 小時 |
| Hacker News | 強關聯詞過濾很嚴 | 168 小時 |
| JPCERT/CC | 25 天前 | 2160 小時 |
| Google Project Zero | 97 天前 | 4320 小時 |

這不是可有可無的調校：把全部 23 個來源加進去後，第一次收集有 4 個回 0 筆
（ESET、Qualys、Project Zero、Hacker News），全都是回看窗不夠。
健康度警示把它們標成 `empty`，補上窗口後 24 個來源全綠、292 筆情報。

### 來源健康度

只看「有沒有拋錯」是不夠的。真正危險的是**連得上但抓不到東西** —— RSS 換網址、
feed 改格式、內容被搬走，這些都不會拋錯，來源會一直顯示正常，
直到有人發現選題庫幾週沒新東西。

`collector.source_health()` 分成六種狀態，情報來源頁與**首頁**都會警示：

| 狀態 | 意思 |
|---|---|
| `ok` | 正常 |
| `error` | 無法連線（`last_error` 有值） |
| `empty` | 連得上，但一筆情報都沒抓到 |
| `stale` | 超過 72 小時沒成功收集 |
| `never` | 尚未收集過，狀態不明 |
| `disabled` | 使用者自己停用的，不算問題 |

### 自訂來源

情報來源頁的「+ 自訂來源」可填任何 RSS/Atom feed，指定層級與最短回看窗。
**加入前一定要先測試通過** —— RSS 解析失敗只設 `bozo` 旗標不丟例外，
直接加進去會變成一個永遠回 0 筆、卻顯示「正常」的來源。

### 實測失敗的來源

清單記在 `collector.py` 的 `BLOCKED_SOURCES`，設定頁上會**以紅色標示為失敗**，
不是用一般說明文字的灰色 —— 那會讓人以為只是補充註解。

分兩類，因為紅色要能被處理才有意義：

- **`transient`** —— 逾時、SSL 中斷、暫時性 4xx。保留 URL，UI 上可**重測**。
  一次逾時就永久列黑名單本來就不對。
- **`permanent`** —— 結構性問題（沒有 feed、需要 OAuth），重測也不會通。

重測通過的話，用「+ 自訂來源」填同一個網址就能加進來。

| 來源 | 原因 | 類別 |
|---|---|---|
| CISA Advisories RSS | 回 403（KEV 的靜態 JSON 可正常存取） | transient |
| BleepingComputer | 回 403，即使帶瀏覽器 User-Agent | transient |
| Akamai Security Research | 回 403 | transient |
| Trend Micro Research | SSL 交握中斷 | transient |
| Sophos News | 連線逾時 | transient |
| Reddit r/netsec | 需要 OAuth 憑證 | permanent |
| Verizon DBIR | 沒有公開 RSS，報告需從網頁下載 | permanent |
| Google TAG / ENISA | feed 回 404 | permanent |
| Mandiant / GCP Threat Intel | 回 200 但內容不是有效 RSS | permanent |

Hacker News 的 Algolia API 是 AND 語意，多詞查詢會查不到東西，所以逐詞查詢再合併，
並用強關聯詞過濾標題（刻意不用單獨的 `hack`，會命中 "Hacker News" 自己）。

---

## 排程與發布

排程只有一種：**自動找熱門消息**（monitor job，週期在設定頁自訂）。
它去所有啟用中的來源抓最新消息，做去重、分群與熱度計分，把值得寫的推到選題庫。
不呼叫 AI，成本極低。

產文與發布**不排程**：

- `AUTO_PUBLISH_ENABLED` 預設 `false`，排程器不啟動發布掃描
- 產文由使用者在選題上按「產生文章」觸發
- 發布渠道目前只有**網站**，產出可直接發布的 HTML

要改成自動產文的話，到自動化頁自己建一個 `job_type=article` 的任務即可 ——
刻意不提供這個範本，因為它會直接開始燒 API 費用。

---

## 已驗證

實際跑過並逐項確認，不是推測：

**情報收集**
```
✅ 14 個啟用來源全數抓取成功，0 個空手
✅ 159 個主題完成分群與四維度計分
✅ 熱度前段為真實事件（SharePoint 遭利用、Cisco ASA 野外攻擊）
✅ 逐一檢查多來源聚類，無過度合併
✅ 候選來源 17 個逐一實測，10 個可用、7 個失敗原因記入 BLOCKED_SOURCES
✅ 回看窗依實測發文間隔設定後，原本 0 筆的 6 個研究來源全部有資料
✅ 來源健康度六種狀態逐一驗證；注入 error/stale 後首頁與來源頁都出現警示
```

**內容產製（DeepSeek V4 Pro）**
```
✅ 完整 pipeline 產出文章：Research → Evidence → 查核 → SEO/GEO → 網站 HTML
✅ 單篇成本 $0.098、34,704 tokens，六個階段都有記帳
✅ 文章章節順序正確（該做什麼在技術細節之前）
✅ Claim 7 筆、ChannelContent 正確產生、HTML 含 2 個 JSON-LD 區塊
✅ 選題與文章全為繁體中文（簡體問題已修）
✅ 語氣規則生效：模型自行寫出「透過 DPI（深度封包檢測）」這類就地解釋
```

**設定與流程**
```
✅ 全新安裝確實是空的（0 來源／0 渠道／0 排程／品牌未設定）
✅ 無來源時執行收集不會自作主張加來源
✅ 設定頁可新增與移除來源／渠道／排程，皆實測
✅ 渠道有已發布內容時刪除被擋下（回 400）
✅ 自訂週期排程建立正確（實測每 90 分鐘）
✅ 排程器啟動時明確記錄不啟用自動發布
✅ 自訂來源驗證：正常 feed 通過、壞網域／非 feed／403 都正確擋下
✅ 52 個 API 端點正常回應
✅ 前端 build 通過（tsc + vite），11 個頁面實測無 JS 錯誤、一律淺色
✅ 後端連不上時顯示可行動的錯誤頁，不再無限轉圈
✅ 調色盤通過 CVD／對比檢查
```

---

## 尚未實作

- **成本上限的強制執行**。`max_cost_per_job` / `daily_budget` / `monthly_budget` 可設定並記錄實際用量（`ai_usage` 表 + Dashboard 顯示），但目前**不會在超標時中斷任務**。
- **社群平台發布 API**。目前只做網站渠道。要加 LinkedIn 等平台，需在 `services/suggestions.py` 的 `CHANNEL_TEMPLATES` 補回，並在 `services/channels.py` 實作對應的 `ChannelAdapter`（OAuth + 貼文 API）。未串接的渠道會明確回報「待手動發布」，不假裝成功。
- **付費研究報告來源**（Gartner / Verizon DBIR）。沒有公開 feed，需人工匯入或採購授權。免費的量化數據來源已納入 Tier 2。
- 使用者認證與多租戶。

---

## Provider 差異

兩家的介面不是換個網址就能通用，`deepseek_provider.py` 處理了三個實測出來的差異：

| | Anthropic | DeepSeek |
|---|---|---|
| 結構化輸出 | 原生 `output_config.format` JSON Schema | **不支援**，傳 `json_schema` 直接 400。改用「schema 寫進 system prompt + `json_object` 模式 + 驗證頂層必填欄位 + 失敗重試一次」 |
| 思考預算 | `thinking: adaptive`，不佔 `max_tokens` | reasoning token **算在 `max_tokens` 裡**。實測 `max_tokens=300` 時 300 個 token 全被思考吃光、`content` 是空字串，所以短任務也有 `MIN_MAX_TOKENS=4000` 下限 |
| 計價 | 單一 input / output 費率 | 分 cache 命中與否，差約 30 倍，API 直接回報命中數；另有離峰折扣。成本一律以尖峰價估算 —— 低估會讓預算上限形同虛設 |
| 拒答 | `stop_reason == "refusal"` | 沒有對應機制，拒答直接寫在內容裡 |

模型下拉選單由後端 `ai/catalogue.py` 依現行 provider 供給，前端不硬寫型號 ——
否則換 provider 後選單還列著上一家的型號，存下去就是一次 404。

## 環境變數

| 變數 | 預設 | 說明 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./cyber.db` | 正式環境改 `postgresql+psycopg://…` |
| `AI_PROVIDER` | `anthropic` | `anthropic` / `deepseek` / `mock`。只能在 .env 設定，UI 不可改 —— 它必須跟金鑰配成一組 |
| `ANTHROPIC_API_KEY` / `DEEPSEEK_API_KEY` | 空 | 對應 provider 的金鑰缺席時自動用 Mock Provider |
| `RESEARCH_MODEL` / `WRITER_MODEL` / `FACT_CHECK_MODEL` | 空 | 留空 = 跟著 provider 走；各階段可用不同模型控成本 |
| `SCHEDULER_ENABLED` | `true` | 設 `false` 可停用排程器 |
| `AUTO_PUBLISH_ENABLED` | `false` | 預設不自動發布。排程只負責找題，產文與發布一律手動觸發 |
| `TIMEZONE` | `Asia/Taipei` | |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | 逗號分隔 |
| `CORS_ALLOW_PRIVATE_NETWORK` | `true` | 放行私有網段任意連接埠，供內網其他機器連入。不開放公網 |

API 文件（FastAPI 自動生成）：`http://localhost:8000/docs`
