# BimaSetu Demo Video: Story and Script

## The story: why Sunita said no

Most Indians still don't buy insurance, and the ones who do often stop
trusting it. India's insurance penetration is 3.7% of GDP, about half the
world's 7.3%, and life insurance has fallen for three years in a row to 2.7%.

Meet Sunita Verma, 38, who runs a kirana shop in Kanpur. Her family needs
cover, and she has the money. She still says no, because of what happened next
door:

1. Her neighbour Rakesh was sold a "term plan" in Hinglish, across a shop
   counter. The agent said: *"25 saal baad paisa bhi wapas milega."* A pure
   term plan pays nothing back at maturity.
2. Rakesh mentioned his BP tablets. The agent waved it off, and the proposal
   form said "no medical history".
3. Years later the claim was questioned over the undisclosed BP. The family had
   no proof of what was said, only the agent's word against theirs.

Rakesh's story is not rare. In FY25, mis-selling ("unfair business practices")
complaints against life insurers rose about 14% to 26,667, roughly 22% of all
life-insurance grievances.

*Sunita, Rakesh and Amit (the Executive) are illustrative characters.*

## Trust decides the sale

In India, insurance is bought from a person, not a product page. Trust breaks
at four points in the sale, and today none of them leaves evidence:

- **The wrong promise.** A point is explained wrongly ("money back", "BP is
  covered from day one") to close the sale.
- **The skipped point.** Exclusions, waiting periods and the free-look period
  are never mentioned.
- **The silent form.** The customer says something about health or habits
  that never reaches the proposal form.
- **No shared record.** Afterwards it is the customer's memory against the
  agent's, and the underwriter never heard the conversation at all.

Trust comes back when both sides can show, word for word, what was promised.
That is what BimaSetu creates: *Bharosa, on record.*

## Sales happen in the customer's language

| What happens | How BimaSetu handles it |
|---|---|
| Executive and customer speak Hinglish, Tanglish, Hindi or Tamil | Gemini listens to the original audio and translates each sentence into English live |
| The original words matter as evidence | The original words and the audio clip are kept as the true record; English is the aid |
| Background noise in a shop | An adaptive noise floor cuts speech into sentences and ignores clicks and bumps |
| The customer reads the policy summary | Shown in Hindi or Tamil, from wording the insurer has approved, not from AI text |
| The customer hears the policy explained again | Played in the Executive's own voice from the conversation, never an AI voice |
| The customer confirms | In their own voice and language; the voice note is transcribed and translated |
| The underwriter reviews | Everything arrives in English, with the original next to it |

## Guardrails for insurers

| Guardrail | What it stops | How it is enforced |
|---|---|---|
| Must-explain checklist per product version | Skipped exclusions, waiting periods, free-look | Points come from the insurer's approved policy wording; each cites a clause ID |
| Wrong-promise detection | "Paisa wapas milega", "BP covered from day one" | Red *Said wrongly* card until the Executive corrects it in the conversation |
| Form-mismatch detection | Health or habit details left off the proposal form | Amber card until the Executive taps *Update form* |
| Server-side submission lock | Submitting an incomplete or mis-sold case | The server refuses (HTTP 423); the button only mirrors it |
| AI never sells | AI pushing products or making underwriting calls | No AI voice reaches the customer; only the underwriter can Accept |
| Model output is checked | AI mistakes changing the record | Code validates every point and clause ID; only the Executive's speech can tick a point |
| Needs recorded first | Selling what earns commission, not what was asked | A different policy type than asked needs a written reason the underwriter sees |
| Consent | Recording without permission | No recording or sale starts without the customer's consent |
| Insights | Repeat problems by region or point | "Which points did Executives in Tamil Nadu miss most?" for training and compliance |

## Demo video script

The rendered video runs 2:28 in 7 scenes. Amit Sharma is the Executive and
Sunita Verma the customer (Kanpur, Hinglish, *Demo Term Plan v2.1*).

| # | Scene | Time | Screen |
|---|---|---|---|
| 1 | The problem | 0:00–0:29 | Title cards |
| 2 | New sale and needs | 0:29–0:49 | New sale tab |
| 3 | Live witness | 0:49–1:27 | Executive console |
| 4 | Lock and submit | 1:27–1:36 | Executive console |
| 5 | Customer confirms | 1:36–1:57 | Customer page (phone) |
| 6 | Underwriter and Trust Record | 1:57–2:17 | Underwriter tab, Trust Record |
| 7 | Insights and close | 2:17–2:28 | Insights tab, end card |

### Scene 1 · The problem

**On screen:** "Meet Sunita." · Rakesh's story · *3.7% of GDP insured* and
*26,667 mis-selling complaints* · *BimaSetu — Bharosa, on record.*

**Voice-over:** "This is Sunita, a shopkeeper in Kanpur. Her family has no
insurance. Her neighbour was promised money back from a term plan, and his BP
never made it onto the form. When he claimed, it was his word against the
agent's. India insures just 3.7% of its GDP, and stories like his are why.
What's missing is trust. BimaSetu puts it on record."

### Scene 2 · New sale and needs

**On screen:** Sunita says what she needs (her own voice) · customer details
in Hinglish · recording consent · *Looking for: Term life insurance* with the
English summary · the policy carousel · proposal form with must-explain points
· consent → **Witness**.

**Voice-over:** "Amit starts a sale in Hinglish. With Sunita's consent,
BimaSetu first records what she actually needs. That clip goes to the
underwriter as proof behind the policy Amit recommends."

### Scene 3 · Live witness

**On screen, in order:**

1. Tap the mic on a point and explain it; the transcript shows the Hinglish
   with English under it. The point turns **✓ Explained** (Clause 1.1), then
   **✓✓ Understood** after *"Haan, ye baat clear hai."*
2. Amit says *"Aur 25 saal baad paisa bhi wapas milega"*: red **Said wrongly ·
   Clause 4.2**, with the correct wording.
3. Sunita says *"BP ki dawai leti hoon, roz ek goli"*: amber **Form mismatch ·
   Clause 2.1**.
4. Amit holds the mic and asks *"Kya baaki hai?"*; the private assistant
   answers in Hinglish, citing CL-4.2 and CL-2.1. Only Amit hears it.
5. Corrected on record, and the form updated with one tap.

**Voice-over:** "Now BimaSetu listens silently. Each sentence is transcribed
and translated live, and the original audio stays as the record. Every
must-explain point ticks when Amit explains it, and again when Sunita says
it's clear. When he says 'money back after 25 years', it flags it in red, with
the exact clause. When Sunita mentions BP tablets, it catches the form
mismatch. And when Amit asks what's left, only he hears the answer. The AI
never speaks to the customer."

### Scene 4 · Lock and submit

**On screen:** All 6 points done → **✓ Submit to underwriting** → **✓ Submitted
to underwriting**, customer link sent.

**Voice-over:** "Submission is locked on the server until every point is
explained and every flag is fixed."

### Scene 5 · Customer confirms

**On screen:** The customer link on a phone: policy overview in Hindi, each
point Amit explained, the voice confirmation and **Trust Record sealed**.

**Voice-over:** "Sunita gets her policy in Hindi, in words the insurer
approved. She hears each point again in Amit's own voice, and confirms in
hers." *(Her confirmation plays: "Yes, I understood everything. It is all
correct.")*

### Scene 6 · Underwriter and Trust Record

**On screen:** The report with 11 checks · *Why this policy* with the needs
clip · the customer's voice note and full conversation · the clause audit ·
**Accept** · **🔏 Trust Record** with **✓ Fingerprint verified**.

**Voice-over:** "The underwriter sees it all in English: her needs, every check
with its clause, her voice, the whole conversation. The underwriter decides,
not the AI. Then everything is sealed into one Trust Record, the same copy for
both sides."

### Scene 7 · Insights and close

**On screen:** Insights answers *"Which points did Executives in Tamil Nadu
miss most this month?"* · end card **BimaSetu — Bharosa, on record** · Built
with Google Gemini.

**Voice-over:** "And insurers see where training is needed. BimaSetu. Bharosa,
on record."

### Left out of this cut

Recent sales, pause and resume, the latency and cost panel, the Tamil callback
question and *Raise requirement*. Use them in a longer version or in live Q&A.

## Sources

- Insurance penetration 3.7% of GDP, life 2.7% in FY25, world 7.3%: IRDAI
  annual report 2024-25, as reported by
  [Deccan Chronicle](https://deccanchronicle.com/business/life-insurance-penetration-further-falls-to-27-in-fy25-irdai-annual-report-1927344)
  and [Angel One](https://www.angelone.in/news/economy/life-insurance-penetration-falls-for-third-year-overall-insurance-coverage-stays-flat-in-fy25).
- 26,667 mis-selling complaints in FY25, up about 14%, about 22% of life
  grievances: IRDAI annual report 2024-25, as reported by
  [Business Standard](https://www.business-standard.com/finance/insurance/misselling-grievances-against-life-insurers-up-14-in-fy25-says-irdai-126010101087_1.html)
  and [Free Press Journal](https://www.freepressjournal.in/business/regulator-irdai-flags-rising-mis-selling-complaints-urges-root-cause-analysis-by-insurers).
- Check these figures against the IRDAI report itself before publishing.
