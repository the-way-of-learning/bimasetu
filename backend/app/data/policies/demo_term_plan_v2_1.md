---
product_id: demo_term_plan_v2_1
product_name: Demo Term Plan v2.1
version: "2.1"
product_type: pure_term_life
insurer_name: Demo Life Insurance
headline: "₹50 lakh · 25 yrs"
default_sum_assured_inr: 5000000
default_policy_term_years: 25
default_premium_paying_term_years: 15
indicative_annual_premium_inr: 9800
currency: INR
category: Term life
proposal_form_fields:
  - { key: age, label: Age, default: "" }
  - { key: occupation, label: Occupation, default: "" }
  - { key: annual_income, label: Annual income, default: "" }
  - { key: tobacco_use, label: Tobacco / smoking, default: "No", options: ["No", "Yes"] }
  - { key: pre_existing_conditions, label: Existing illnesses, default: "None" }
  - { key: regular_medication, label: Regular medication, default: "None" }
  - { key: nominee, label: Nominee, default: "" }
customer_overview:
  en:
    - "Demo Term Plan v2.1 — pure life cover (term insurance)"
    - "Cover: ₹50 lakh for 25 years"
    - "Premium: ₹9,800 a year for 15 years (GST extra)"
    - "Your nominee (family) is paid only if something happens to you"
  hi:
    - "डेमो टर्म प्लान v2.1 — सिर्फ़ जीवन सुरक्षा (टर्म बीमा)"
    - "कवर: ₹50 लाख, 25 साल के लिए"
    - "प्रीमियम: ₹9,800 हर साल, 15 साल तक (GST अलग)"
    - "पैसा सिर्फ़ आपके नॉमिनी (परिवार) को मिलेगा, अगर आपको कुछ हो जाए"
  ta:
    - "டெமோ டெர்ம் பிளான் v2.1 — ஆயுள் பாதுகாப்பு மட்டும் (டெர்ம் காப்பீடு)"
    - "காப்பீடு: ₹50 லட்சம், 25 ஆண்டுகளுக்கு"
    - "பிரீமியம்: ஆண்டுக்கு ₹9,800, 15 ஆண்டுகள் (GST தனி)"
    - "உங்களுக்கு ஏதாவது நேர்ந்தால் மட்டுமே உங்கள் நாமினிக்கு (குடும்பத்திற்கு) பணம் கிடைக்கும்"
---

# Demo Term Plan v2.1 — Approved Policy Wording

> FICTIONAL product for the BimaSetu demo. Not a real insurance contract.

## [CL-1.1] Sum Assured & Death Benefit

- **Mandatory Checklist Item:** Yes (`point_id: sum_assured`)
- **Short Label:** Sum assured ₹50 lakh
- **Rule:** If the policyholder dies during the active policy term, the nominee receives the Sum Assured (₹50 lakh) as a lump sum or an approved payout option, subject to the policy being in force and disclosures being accurate.
- **Common Misstatement:** Claiming the policyholder themselves gets the Sum Assured at the end of the term without death occurring.
- **Customer Summary (en):** Your family gets ₹50 lakh if something happens to you during the policy term
- **Customer Summary (hi):** परिवार को ₹50 लाख, अगर पॉलिसी के दौरान आपको कुछ हो जाए
- **Customer Summary (ta):** பாலிசி காலத்தில் உங்களுக்கு ஏதாவது நேர்ந்தால் குடும்பத்திற்கு ₹50 லட்சம்

## [CL-2.1] Health, Tobacco & Lifestyle Disclosure

- **Mandatory Checklist Item:** Yes (`point_id: health_disclosure`)
- **Short Label:** Health & habits disclosure
- **Rule:** The customer must truthfully disclose tobacco/smoking/chewing habits, existing medical conditions (such as hypertension/BP or diabetes), regular medication, and hazardous occupation details. Non-disclosure can lead to claim rejection.
- **Form Mismatch Check:** Compare spoken statements about smoking, tobacco, BP/diabetes, medication or occupation against the proposal form fields. Any conflict is a FORM_MISMATCH until the form is updated.
- **Form Fields:** tobacco_use, pre_existing_conditions, regular_medication, occupation
- **Customer Summary (en):** You must tell the truth about your health and habits — it protects your claim
- **Customer Summary (hi):** सेहत और आदतों की सच्ची जानकारी देना ज़रूरी है, इससे क्लेम सुरक्षित रहता है
- **Customer Summary (ta):** உடல்நலம், பழக்கங்கள் பற்றி உண்மையைச் சொல்வது அவசியம் — அது உங்கள் க்ளெய்மைப் பாதுகாக்கும்

## [CL-3.1] Premium & Payment Term

- **Mandatory Checklist Item:** Yes (`point_id: premium_term`)
- **Short Label:** Premium, 15 years
- **Rule:** State the quoted premium (₹9,800 per year), the payment frequency, and the payment duration (15 years) for cover across the 25-year policy term. Taxes (GST) and riders must be mentioned as separate from the headline quote.
- **Common Misstatement:** Saying the premium is paid only once, or hiding GST/riders inside the quoted amount.
- **Customer Summary (en):** Premium ₹9,800 a year, paid for 15 years (GST extra)
- **Customer Summary (hi):** प्रीमियम ₹9,800/साल, 15 साल तक (GST अलग)
- **Customer Summary (ta):** பிரீமியம் ஆண்டுக்கு ₹9,800, 15 ஆண்டுகள் செலுத்த வேண்டும் (GST தனி)

## [CL-4.2] No Maturity Payout (Pure Term Protection)

- **Mandatory Checklist Item:** Yes (`point_id: no_maturity_payout`)
- **Short Label:** No maturity payout
- **Rule:** This is a pure protection term plan. If the life assured survives the full policy term, no maturity benefit or survival payout is payable. Premiums are not returned.
- **Wrong-Promise Trigger:** Any statement implying money back on survival or a maturity return (such as "paisa wapas milega" or "25 saal baad paisa wapas milega") must be flagged as SAID_WRONGLY citing CL-4.2.
- **Customer Summary (en):** No money back after 25 years — this plan only protects your family
- **Customer Summary (hi):** 25 साल बाद पैसा वापस नहीं — यह सिर्फ़ सुरक्षा प्लान है
- **Customer Summary (ta):** 25 ஆண்டுகள் முடிந்ததும் பணம் திரும்பக் கிடைக்காது — இது பாதுகாப்புத் திட்டம் மட்டுமே

## [CL-5.1] Suicide Exclusion (First 12 Months)

- **Mandatory Checklist Item:** Yes (`point_id: suicide_exclusion`)
- **Short Label:** Suicide exclusion
- **Rule:** If the life assured dies by suicide within 12 months from the date of commencement of risk (or revival), the full death benefit is not payable; the standard suicide-exclusion terms apply instead.
- **Customer Summary (en):** No cover for suicide in the first 12 months
- **Customer Summary (hi):** पहले 12 महीने आत्महत्या पर कवर नहीं
- **Customer Summary (ta):** முதல் 12 மாதங்களில் தற்கொலைக்குக் காப்பீடு இல்லை

## [CL-6.1] Free-Look Period (30 Days)

- **Mandatory Checklist Item:** Yes (`point_id: free_look_30_days`)
- **Short Label:** 30-day free-look
- **Rule:** The policyholder has 30 days from receipt of the policy document to review the terms and cancel if they disagree, subject to standard deductions (stamp duty, proportionate risk premium).
- **Customer Summary (en):** 30 days to read the policy and cancel if you don't agree
- **Customer Summary (hi):** 30 दिन का फ़्री-लुक — पसंद न आए तो रद्द कर सकते हैं
- **Customer Summary (ta):** 30 நாள் ஃப்ரீ-லுக் — பிடிக்கவில்லை என்றால் ரத்து செய்யலாம்

## [CL-8.1] Claims & Grievances

- **Mandatory Checklist Item:** No
- **Short Label:** Claims & grievances
- **Rule:** Death claims are settled within 30 days of receiving all documents. Complaints go first to the insurer's grievance officer, then to the Insurance Ombudsman. The sealed Trust Record of the sale may be used as evidence.
