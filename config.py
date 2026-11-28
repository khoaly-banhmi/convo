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

# How many items of each kind go into one digest.
ITEMS_PER_SECTION = {"ted": 2, "science": 3, "bear": 2, "carnival": 1}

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

# A carnival call older than this many days is skipped (the month is over).
CARNIVAL_MAX_AGE_DAYS = 35
