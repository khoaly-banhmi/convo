// KhoaLy.Convo digest trigger (Cloudflare Worker with a Cron Trigger).
//
// GitHub's own schedule is best effort and has skipped this repo's 7 AM runs,
// so this Worker starts the "Daily digest" workflow through GitHub's API instead.
// Cron Triggers run in UTC: the Worker fires at 12:02 and 13:02 UTC and only
// starts the workflow when it is the 7 o'clock hour in College Station, which
// covers both daylight and standard time. digest.py still sends at most once
// per local day, so an extra start never sends a second email.
//
// Needs one Worker secret: GITHUB_TOKEN, a fine-grained GitHub token limited to
// khoaly-banhmi/convo with "Actions: Read and write". Never put it in this file.

const OWNER = "khoaly-banhmi";
const REPO = "convo";
const WORKFLOW = "digest.yml";
const BRANCH = "main";
const TIMEZONE = "America/Chicago";
const LOCAL_HOUR = 7;
const ATTEMPTS = 3;

export function localHour(date, timeZone = TIMEZONE) {
  const text = new Intl.DateTimeFormat("en-US", {
    timeZone, hour: "numeric", hourCycle: "h23",
  }).format(date);
  return Number(text);
}

async function startDigest(token) {
  const url = `https://api.github.com/repos/${OWNER}/${REPO}/actions/workflows/${WORKFLOW}/dispatches`;
  let last = "";
  for (let i = 1; i <= ATTEMPTS; i++) {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "convo-digest-trigger",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: BRANCH }),
    });
    if (res.status === 204) return;
    last = `HTTP ${res.status}: ${(await res.text()).slice(0, 300)}`;
    // 401/403/404 mean a bad or under-scoped token; retrying will not help.
    if ([401, 403, 404, 422].includes(res.status)) break;
    if (i < ATTEMPTS) await new Promise((r) => setTimeout(r, 20000));
  }
  throw new Error(`Could not start the Daily digest workflow (${last})`);
}

export default {
  async scheduled(controller, env) {
    const when = new Date(controller.scheduledTime);
    if (localHour(when) !== LOCAL_HOUR) {
      console.log(`Skipped: ${when.toISOString()} is not the ${LOCAL_HOUR} AM hour in ${TIMEZONE}.`);
      return;
    }
    if (!env.GITHUB_TOKEN) {
      throw new Error("The Worker secret GITHUB_TOKEN is not set.");
    }
    await startDigest(env.GITHUB_TOKEN);
    console.log("Started the Daily digest workflow.");
  },
};
