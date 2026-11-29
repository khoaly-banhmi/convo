# Digest trigger (Cloudflare Worker)

GitHub's scheduled runs are best effort and skipped this repo's 7 AM digest, so
this Worker starts the **Daily digest** workflow at 7 AM College Station time
through GitHub's API. Cloudflare Cron Triggers fire on time.

## 1. GitHub token
GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token.
- Repository access: **Only select repositories** → `khoaly-banhmi/convo`
- Repository permissions: **Actions → Read and write** (Metadata: read-only is added for you)
- Copy the token. When it expires, the digest stops starting; make a new one and update the secret.

## 2. Worker (Cloudflare dashboard)
1. **Workers & Pages → Create → Create Worker** (Hello World), name it `convo-digest-trigger`, **Deploy**.
2. **Edit code**, replace everything with `worker/index.js`, **Deploy**.
3. **Settings → Variables and Secrets → Add**: type **Secret**, name `GITHUB_TOKEN`, value = the token. Deploy.
4. **Settings → Trigger events (Cron Triggers) → Add**: cron `2 12,13 * * *`.

Or, with the Wrangler CLI from this folder: `npx wrangler secret put GITHUB_TOKEN`, then `npx wrangler deploy`.

## Checking it
The next morning, Actions → Daily digest shows a run with event **workflow_dispatch** a minute or two after 7 AM.
The Worker's **Logs** tab shows "Started the Daily digest workflow." (or "Skipped" for the other UTC slot).
