"""Writing prompts, grouped by the Bear Blog tag a reply will get by default.

Tags match the spelling already used on khoaly.xyz. Add, remove or rewrite
prompts freely; the rotation picks them up automatically.
"""

PROMPTS = {
    "today-I-learned": [
        "What did you learn in class or lab this week that explains something ordinary? "
        "Start with the everyday thing, then the science.",
        "Pick one equation or rule of thumb you used this week. Where does it show up outside the classroom?",
        "What surprised you in something you read or watched recently? Explain it to a friend who skipped that class.",
        "Name a process you walk past every day (a coffee machine, a cooling tower, a traffic light). "
        "How does it actually work?",
    ],
    "canbebetter": [
        "Name one everyday thing on campus or in town that annoyed you this week. "
        "What is wrong with it, and what would a better design look like?",
        "Which app, form, or sign confused you recently? Describe how you would fix it.",
        "Pick a small waste you noticed this week (packaging, energy, time). How could it be designed out?",
    ],
    "AI": [
        "Where did an AI tool help or fail you this week? What did you still have to do yourself?",
        "What is one thing you would never hand to an AI, and why?",
    ],
    "web": [
        "What do you like about having your own corner of the web? What would you change about it?",
        "Share a small website or blog you found recently and what made it feel human.",
    ],
    "vietnam": [
        "What is one thing from Ho Chi Minh City you miss this week, and what is its closest equivalent where you are now?",
        "Describe a Vietnamese habit, food, or phrase you had to explain to someone recently.",
    ],
    "photography": [
        "Look through the photos on your phone from the last few days. Pick three and tell the story that connects them.",
        "Where did you walk this week? Write a short tour of it, with photos.",
    ],
}


def pick_prompt(day_number: int) -> tuple[str, str]:
    """Return (tag, prompt) for a given day. Cycles tags daily, prompts weekly."""
    tags = list(PROMPTS)
    tag = tags[day_number % len(tags)]
    options = PROMPTS[tag]
    prompt = options[(day_number // len(tags)) % len(options)]
    return tag, prompt
