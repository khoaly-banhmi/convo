"""Non-secret settings. Secrets come from environment variables (GitHub Secrets).

Edit this file to change feeds, keywords, timing, or site details.
"""

# --- Timing -----------------------------------------------------------------
TIMEZONE = "America/Chicago"   # College Station
DIGEST_HOUR = 7                # digest goes out on the first run at or after 7:00 local

# --- Bear Blog --------------------------------------------------------------
BEAR_BASE = "https://bearblog.dev"
BEAR_SUBDOMAIN = "khoa"        # from bearblog.dev/khoa/dashboard/
SITE_URL = "https://khoaly.xyz"

# Added to the end of every post. Copied from the body of your Bear post template
# (Bear only applies that template in the dashboard editor, not to API posts).
# Bear fills in {{ post_title }} when the page is shown.
POST_FOOTER = """<div class="reply-email">
  <a href="mailto:hello@khoaly.xyz?subject=Re:%20{{ post_title }}">Reply to this post</a>
</div>"""

# --- Photos -----------------------------------------------------------------
# Bear resizes uploads to 1200 px wide and re-encodes to WebP, so we match that
# width before upload to keep files small (Bear's limit is 10 MB per file).
MAX_IMAGE_WIDTH = 1200
JPEG_QUALITY = 92

# --- Digest sources (all verified as working feeds, Nov 2026) ---------------
FEEDS = {
    "ted": [
        ("TED Talks Daily", "https://feeds.acast.com/public/shows/67587e77c705e441797aff96"),
    ],
    "science": [
        ("Quanta Magazine", "https://www.quantamagazine.org/feed/"),
        ("Grist", "https://grist.org/feed/"),
        ("ScienceDaily: Environmental Science",
         "https://www.sciencedaily.com/rss/earth_climate/environmental_science.xml"),
    ],
    "bear": [
        ("Bear Discover", "https://bearblog.dev/discover/feed/"),
    ],
    "carnival": [
        ("IndieWeb Carnival", "https://iwcarnival.sploot.com/feed.xml"),
    ],
}

# How many items of each kind go into one digest, and at most how many from one source.
ITEMS_PER_SECTION = {"ted": 2, "science": 3, "bear": 2, "carnival": 1}
MAX_PER_SOURCE = 2

# Science items are ranked by how many of these words appear in title + summary.
# Taken from your stated interests (sustainability, circular economy, renewable
# fuels, ChemE, carbon capture) and your blog tags.
KEYWORDS = [
    "sustainab", "circular", "recycl", "reuse", "waste", "plastic", "polymer",
    "renewable", "fuel", "hydrogen", "biofuel", "solar", "wind", "battery",
    "energy", "carbon", "co2", "capture", "climate", "emission",
    "chemical", "chemistry", "catalys", "material", "water", "food", "coffee",
    "engineer", "physics", "fluid", "vietnam", "texas",
]
