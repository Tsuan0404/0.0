# Cat Trial Web - Render 部署版

這個版本已經整理成可直接部署到 Render 的 Flask 專案。

## 功能
- 飼主公開登記頁
- 症狀勾選 + 嚴重度評分
- 照片上傳
- 後台登入
- 儀表板統計
- 組別管理
- 療法管理
- 患貓詳情與追蹤記錄
- 支援 Render PostgreSQL

## 本地執行
```bash
pip install -r requirements.txt
python app.py
```

## Render 一鍵部署
### 方法 1：用 `render.yaml`
1. 把整個專案上傳到 GitHub。
2. 到 Render 建立 Blueprint。
3. 選取這個 repo。
4. Render 會自動建立：
   - Web Service
   - PostgreSQL Database
5. 把 `ADMIN_PASSWORD` 設成你自己的後台密碼。
6. 部署完成後，開啟網址即可。

### 方法 2：手動建立 Web Service
1. New > Web Service
2. 連接 GitHub repo
3. Build Command:
   ```
   pip install -r requirements.txt
   ```
4. Start Command:
   ```
   gunicorn app:app
   ```
5. Environment Variables:
   - `SECRET_KEY`：任意長字串
   - `ADMIN_PASSWORD`：你的後台密碼
   - `DATABASE_URL`：可接 Render Postgres；若不填會退回 SQLite

## Render 注意事項
- Render Web Service 必須綁定 `0.0.0.0` 與 `PORT`，本專案已處理。
- 正式環境建議使用 PostgreSQL，不要長期用 SQLite。
- Render 本機磁碟不是永久儲存，照片上傳若要長期保存，建議後續改接 S3 / Cloudinary。

## 預設後台登入
- 路徑：`/admin`
- 預設密碼：`admin1234`
- 正式上線前請改掉 `ADMIN_PASSWORD`
