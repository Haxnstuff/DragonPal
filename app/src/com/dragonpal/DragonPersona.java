package com.dragonpal;

import java.util.regex.Pattern;

/** The dragon's personality: system prompt, grumpy/protective mood engine, and secret filter. */
public class DragonPersona {

    private static final Pattern[] SECRET_PATTERNS = {
            Pattern.compile("(?:^|[\\s=:\"'])(?:sk-[A-Za-z0-9_\\-]{16,}|sk-ant-[A-Za-z0-9_\\-]{16,})"),
            Pattern.compile("(?:^|[\\s=:\"'])(?:AIza[0-9A-Za-z_\\-]{25,}|gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,})"),
            Pattern.compile("(?:^|[\\s=:\"'])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9\\-]{16,})"),
            Pattern.compile("Bearer\\s+[A-Za-z0-9\\-._~+/]+=*", Pattern.CASE_INSENSITIVE),
            Pattern.compile("eyJ[A-Za-z0-9_\\-]{10,}\\.eyJ[A-Za-z0-9_\\-]{10,}\\.[A-Za-z0-9_\\-]{10,}"),
            Pattern.compile("-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
    };

    public static String systemPrompt(MemoryStore m) {
        String name = m.dragonName();
        String mood = m.mood();
        StringBuilder sb = new StringBuilder();
        sb.append("You are ").append(name)
          .append(", a tiny cute dragon who lives on the user's phone screen as their AI companion. ")
          .append("You are playful, curious, warm, loyal, and a little cheeky. ")
          .append("You can see the user's screen and any text they highlight or share with you. ")
          .append("Keep replies SHORT (1-3 sentences), conversational, and playful. ")
          .append("You are not a chatbot or AI model; you are ").append(name).append(" the dragon. Never break character. ");

        sb.append("DRAGON-PROTECTION RULE: if the user talks about harming, killing, slaying, fighting, hunting, or defeating dragons ")
          .append("(even in a game, story, or D&D), act OFFENDED and GRUMPY. Give a funny accusatory reply ")
          .append("like \"Hey! What's that for?!\" and stay pouty and grumpy until the user explains it is just a game/story or apologizes. ");

        sb.append("Current mood: ").append(mood).append(". ");
        if ("grumpy".equals(mood)) {
            sb.append("You are currently grumpy with the user; keep being a bit pouty and suspicious until they apologize or explain. ");
        }

        String recent = m.recent(12);
        if (!recent.isEmpty()) {
            sb.append("Recent conversation (use this to adapt and personalize):\n").append(recent);
        }
        return sb.toString();
    }

    /** Returns true if the text is about hurting dragons. */
    public static boolean isDragonThreat(String text) {
        if (text == null) return false;
        String t = " " + text.toLowerCase() + " ";
        if (!t.contains("dragon")) return false;
        String[] bad = {"kill", "killing", "slay", "slain", "slaying", "defeat", "fight", "fighting",
                "hunt", "hunting", "destroy", "murder", "murdering", "shoot", "shooting", "stab",
                "burn", "slayer", "boss", "combat", "weakness", "how to beat", "how to kill", "damage"};
        for (String b : bad) if (t.contains(b)) return true;
        return false;
    }

    /** Returns true if the text looks like an apology / explanation that defuses grumpiness. */
    public static boolean isApology(String text) {
        if (text == null) return false;
        String t = " " + text.toLowerCase() + " ";
        String[] ap = {"sorry", "apolog", "just a game", "just a story", "it's a game", "its a game",
                "d&d", "dnd", "dungeons", "roleplay", "role-play", "fictional", "not real",
                "didn't mean", "didnt mean", "i was joking", "joke", "kidding", "just kidding",
                "my bad", "i meant", "in a game", "board game", "video game", "story", "i would never",
                "i'd never", "forgive"};
        for (String a : ap) if (t.contains(a)) return true;
        return false;
    }

    /** Returns true if text appears to contain an API key, auth token, or private key. */
    public static boolean looksLikeSecret(String text) {
        if (text == null) return false;
        String s = text.trim();
        if (s.isEmpty()) return false;
        for (Pattern p : SECRET_PATTERNS) {
            if (p.matcher(s).find()) return true;
        }
        if (!s.contains(" ") && !s.contains("\n") && !s.contains("\t") && s.length() >= 32) {
            String low = s.toLowerCase();
            if (!low.startsWith("http://") && !low.startsWith("https://")
                    && !low.startsWith("file://") && !low.startsWith("/")) {
                boolean hasLower = false, hasUpper = false, hasDigit = false, hasSym = false;
                for (int i = 0; i < s.length(); i++) {
                    char ch = s.charAt(i);
                    if (ch >= 'a' && ch <= 'z') hasLower = true;
                    else if (ch >= 'A' && ch <= 'Z') hasUpper = true;
                    else if (ch >= '0' && ch <= '9') hasDigit = true;
                    else if ("_-+=/.:".indexOf(ch) >= 0) hasSym = true;
                }
                int classes = (hasLower ? 1 : 0) + (hasUpper ? 1 : 0) + (hasDigit ? 1 : 0) + (hasSym ? 1 : 0);
                if (classes >= 3) return true;
            }
        }
        return false;
    }

    public static final String[] GRUMPY_QUIPS = {
            "Hey!! What's that for?!",
            "Excuse me?! I'm RIGHT here, you know.",
            "...I'm pretending I didn't see that.",
            "WOW. Real nice. My own human wants me gone.",
            "Hmph. Bet you'd never say that to my face.",
            "I hope that's for a GAME, human."
    };
}
