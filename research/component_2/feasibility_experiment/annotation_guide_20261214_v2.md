# Audience-signal annotation guide — calibrated v2.0

Version: c2.intent-guide.20261214.v2.0
Date: 14 December 2026
Status: frozen operational guide for the next annotation round. This is not a
validated model, independent reliability result or retrospective relabelling.

## Purpose and provenance

Classify the communicative intent of public audience comments, separately from
whether they request content/programme action from the channel being analysed.
Preserve legitimate reactions and discussion; do not equate low information
content with spam. This guide incorporates collaborative calibration using
24 initial comments plus 16 deliberately selected boundary cases. The latter
are not a random sample. Seven initial cases and all 16 targeted cases have
explicitly recorded researcher confirmations; remaining initial cases only
have the original human labels and assistant desk-review notes.

Original responses and post-discussion decisions remain separate. A reported
teammate opinion is not a measured independent annotation agreement result.
This version clarifies historical boundaries, notably outside-channel content
requests; older labels are NOT assumed automatically compatible.

## Read and decide

Read the exact comment, video title and available parent comment. Use the
description when needed. Record context_needed when context resolves the
intent. Do not invent a missing parent, target, sentiment or intended action.
Select one primary signal, optionally secondary signals, then independently
select channel actionability and spam status. Record uncertainty/reasoning.

| Primary signal | Operational rule |
| --- | --- |
| EXPLICIT_CONTENT_REQUEST | An identifiable request to produce, upload, repeat or cover specific content, a topic, episode or guest. A request may address another creator; that affects channel actionability separately. |
| CONTENT_CHANGE_PREFERENCE | A requested change to existing programme presentation, format, schedule/frequency, duration, coverage arrangement or operation. |
| INFORMATION_NEED | A genuine request for facts, clarification, timing, contact details or the location/link of existing content. |
| CONTENT_QUALITY_FEEDBACK | An assessment of a specific performance/production/presentation dimension, such as pitch, voice control or presenter intelligibility. Can be positive or negative. |
| TOPICAL_INTEREST_OR_DISCUSSION | A substantive opinion, claim, denial, argument, prediction or topical contribution. Can be short; can supply information in a reply. |
| ORDINARY_REACTION | General cheering, praise, encouragement, thanks, emotion, blessings or banter without a specific substantive assessment/request. Emoji-only reactions belong here unless other evidence changes the reading. |
| SPAM_OR_IRRELEVANT | Unsolicited promotion/deceptive solicitation or content unrelated to the video/conversation. This combined category does NOT automatically imply spam. |
| UNCLEAR | Available evidence is insufficient to determine primary intent. Do not expand an incomplete fragment into a guessed meaning. |

## Calibrated boundaries

- Substantive topic statement/denial versus reaction: `නීතිය සැමට ඉහලින්`
  and a contextual `Boru bn owa` can be discussion. Length alone is not a rule.
- General praise such as "next level performance" and winner encouragement is
  reaction without a specific quality dimension. Presenter voice clarity,
  pitch and voice control are specific quality feedback, including when positive.
- A person's appearance insult does not imply acting/makeup/production criticism
  unless the text actually expresses that assessment. Hostility alone is not spam.
- "Upload the full episode" is a content-item request; "give the link where
  the full episode already exists" is an information/location request.
- Daily publishing or adding programme minutes to show all performances is a
  programme change in the calibrated cases. A return to the former presenter/
  programme arrangement is also a change; a specific archived-episode upload
  request must be read separately rather than assumed to mean format change.
- Political sarcasm can coexist with a concrete content request. The calibrated
  request for a video addressed to @iraj is explicit content request but not
  actionable demand directed at the analysed news channel. Do not classify all
  sarcastic or outside-channel requests as discussion.
- Imperative/please wording alone does not imply content demand: advice to
  learn about technology does not itself ask for a new explanatory video.
- Rhetorical questions introducing an opinion need not be INFORMATION_NEED.
  Judge this from the whole comment, not a question mark or "my question" alone.
- A reply supplying the requested resource is a topical contribution, not a
  new request. Use available parent context to resolve its function.
- Real-world policy proposals to government/public agencies do not automatically
  request media content. A contestant winning wish does not automatically ask
  the producer to manipulate the result. Read an actual programme-rule change
  separately from general support or debate about an outcome.

For mixed intent, prioritize the identifiable requested content/programme
action over surrounding praise/criticism when it is the principal purpose.
When both an item request and a format change are substantive, decide the
main requested action from the whole comment and record the secondary signal.
No automatic category ranking resolves every mixed case. Flag genuine ambiguity.

## Independent channel-actionability decision

- YES: an identifiable content or programme action requested of the analysed
  channel/programme. Brief requested_action is required; record target/topic
  where explicit. This is a demand signal, not proof the request is feasible.
- NO: no such request: ordinary feedback, discussion, factual/location questions,
  requests directed solely to other creators, or real-world policy actions.
- UNCLEAR: target/action is genuinely unresolved with available evidence.

Do not infer actionability directly from primary label. A specific request to
another creator can be EXPLICIT_CONTENT_REQUEST + NO. A question can imply an
action only if the actual channel-directed content action is identifiable.

## Independent spam decision

SPAM: evidence of unsolicited promotional referral, scam/deceptive solicitation
or artificial-engagement solicitation. This is the study definition, not an
automatic assertion that YouTube removed the comment or that the author is a bot.
NOT_SPAM: a legitimate audience contribution under that definition, including
reaction, criticism, information, or a relevant resource reply. This label does
not certify factual truth, safety or authenticity of the commenter.
UNCLEAR: evidence/context does not resolve whether the comment is spam.

A URL, phone number, investment keyword, insult, repeated word or emoji alone
is not decisive. An unrelated crypto promotion on a music video is spam even
without a link. A requested-song link supplied in reply can be legitimate.
Unrelated non-promotional material may be primary SPAM_OR_IRRELEVANT + NOT_SPAM.

For a bare channel URL with unverified purpose/relevance, retain UNCLEAR where
evidence is insufficient. In the calibrated cat-channel example, the researcher
reported inspecting the destination and judged it unrelated promotion; that
SPAM decision uses external context and is explicitly flagged as such.

Behavioural claims about repeated posting, ownership, bots or coordinated
manipulation require observed evidence beyond one isolated text.

## Context policy for the next main round

Standard annotation/model inputs: exact comment, video title and available
parent comment, with missing context explicitly marked. Preserve descriptions
as optional reference and record if they were needed. Keep script metadata
separate from language claims; Latin text is not automatically English.

Do not silently open external URLs while labelling the primary main sample.
If a destination is necessary, record uncertainty first and flag external
verification for separate adjudication. Record who inspected it and what was
observed. Never score a comment-only model as if it received that context.
The two already-inspected calibration link cases remain calibration-only.
Compare context-aware and text-only models using the same declared information
conditions; do not attribute every error to context without testing.

## Records and changes

Save annotator ID, round, UTC timestamp, guide version, original decisions,
optional secondary intent/evidence, review flag and notes. Any quoted evidence
must be exact raw comment text. Blank is unannotated, not NO.
Keep every original response and subsequent adjudication/version separately.
No new human decision is generated from a retrieval keyword or model prediction.
Policy changes require a new guide version and a documented re-review of
affected existing labels. Repeating with changed rules is policy migration;
same-rules hidden repeat annotation can assess intra-annotator consistency.

## Supporting sources and their limits

- Alberto, Lochter & Almeida (2015), TubeSpam / YouTube Spam Collection:
  https://archive.ics.uci.edu/dataset/380/youtube+spam+collection
  supports manually labelled comment-level spam/ham benchmarking; it does not
  validate this Sinhala/code-mixed eight-signal scheme.
- YouTube spam policy: https://support.google.com/youtube/answer/2801973
  platform context for unsolicited promotion/deception and artificial engagement,
  not a substitute for a study's operational criteria and label validation.
- Sureka (2011): https://arxiv.org/abs/1103.5044
  distinguishes behavioural spammer detection from isolated comment judgement.

The eight labels, channel-actionability definition and boundaries above are
the study's operational choices, informed by literature and calibration; do
not claim that an existing paper supplied or validated the entire scheme.
