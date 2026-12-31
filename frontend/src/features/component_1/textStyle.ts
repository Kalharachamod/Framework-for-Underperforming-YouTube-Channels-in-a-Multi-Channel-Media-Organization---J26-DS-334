/**
 * The text-style features of a typed title and description, in the browser, for "Suggestions from similar channels"
 * in Plan a video. A copy of title_features and description_features of backend/services/component_1/text_style.py
 * (itself a copy of the research code); frontend/tests/c1_text_style_cases.json holds the Python values for
 * invented text, and both test suites check them. The text never leaves this module: only counts come out.
 */

// Python's str.isspace() and the \s of its re module on str.
const SPACE = "\\t\\n\\v\\f\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const SPACE_NOT_NEWLINE = "\\t\\v\\f\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const IS_SPACE = new RegExp(`^[${SPACE}]$`, "u");
const SPACES = new RegExp(`[${SPACE}]+`, "u");
const HASHTAG = new RegExp(`#[^${SPACE}#]+`, "gu");
const URL = new RegExp(`(?:https?://|www\\.)[^${SPACE}]+`, "gu");
// A line that starts (after spaces, optionally inside ( or [) with m:ss, mm:ss or h:mm:ss; tested line by line, as
// Python's ^ with MULTILINE starts a line only after "\n".
const TIMESTAMP_LINE = new RegExp(`^[${SPACE_NOT_NEWLINE}]*[(\\[]?[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?(?![0-9])`, "u");
const DECIMAL = /^\p{Nd}$/u;
const NOT_COUNTED = new Set(["\u200c", "\u200d", "\ufe0e", "\ufe0f"]);
const SEPARATORS = new Set(["|", "-", ":"]);

export type TitleFeatures = Record<
  "title_chars" | "title_words" | "title_has_digit" | "title_question_count" | "title_exclamation_count" | "title_emoji_count"
  | "title_upper_share_latin" | "title_sinhala_share" | "title_latin_share" | "title_tamil_share" | "title_separator_count"
  | "title_hashtag_count", number>;
export type DescriptionFeatures = Record<
  "description_chars" | "description_lines" | "description_url_count" | "description_hashtag_count"
  | "description_has_timestamps" | "description_is_empty", number>;

/** NFC, then "\r\n" and "\r" become "\n". */
function normalize(text: string): string {
  return text.normalize("NFC").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
}

const isSpace = (ch: string) => IS_SPACE.test(ch);
const isAscii = (ch: string) => (ch >= "A" && ch <= "Z") || (ch >= "a" && ch <= "z");
const between = (ch: string, low: number, high: number) => { const cp = ch.codePointAt(0) as number; return cp >= low && cp <= high; };
const isSinhala = (ch: string) => between(ch, 0x0d80, 0x0dff);
const isTamil = (ch: string) => between(ch, 0x0b80, 0x0bff);
const isLatin = (ch: string) => isAscii(ch) || (between(ch, 0x00c0, 0x024f) && ch !== "\u00d7" && ch !== "\u00f7");
const isEmoji = (ch: string) => between(ch, 0x1f000, 0x1faff) || between(ch, 0x2600, 0x27bf) || between(ch, 0x2b00, 0x2bff);
const share = (part: number, whole: number) => (whole ? part / whole : NaN);
const count = (items: string[], test: (ch: string) => boolean) => items.filter(test).length;
const matches = (text: string, pattern: RegExp) => (text.match(pattern) ?? []).length;

/** A title or description with nothing but white space counts as left blank (the channel's typical value is used). */
export function blank(text: string): boolean {
  return Array.from(text).every(isSpace);
}

export function titleFeatures(title: string): TitleFeatures {
  const t = normalize(title);
  const chars = Array.from(t);  // code points, as Python's len()
  const counted = chars.filter((ch) => !isSpace(ch) && !NOT_COUNTED.has(ch));
  const ascii = chars.filter(isAscii);
  return {
    title_chars: chars.length,
    title_words: t.split(SPACES).filter(Boolean).length,
    title_has_digit: chars.some((ch) => DECIMAL.test(ch)) ? 1 : 0,
    title_question_count: count(chars, (ch) => ch === "?"),
    title_exclamation_count: count(chars, (ch) => ch === "!"),
    title_emoji_count: count(chars, isEmoji),
    title_upper_share_latin: share(count(ascii, (ch) => ch >= "A" && ch <= "Z"), ascii.length),
    title_sinhala_share: share(count(counted, isSinhala), counted.length),
    title_latin_share: share(count(counted, isLatin), counted.length),
    title_tamil_share: share(count(counted, isTamil), counted.length),
    title_separator_count: count(chars, (ch) => SEPARATORS.has(ch)),
    title_hashtag_count: matches(t, HASHTAG),
  };
}

export function descriptionFeatures(description: string): DescriptionFeatures {
  const d = normalize(description);
  const empty = blank(d);
  return {
    description_chars: Array.from(d).length,
    description_lines: empty ? 0 : d.split("\n").length,
    description_url_count: matches(d, URL),
    description_hashtag_count: matches(d, HASHTAG),
    description_has_timestamps: d.split("\n").some((line) => TIMESTAMP_LINE.test(line)) ? 1 : 0,
    description_is_empty: empty ? 1 : 0,
  };
}
