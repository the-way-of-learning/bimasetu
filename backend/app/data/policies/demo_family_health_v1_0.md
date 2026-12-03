---
product_id: demo_family_health_v1_0
product_name: Demo Family Health Shield v1.0
version: "1.0"
product_type: family_floater_health
insurer_name: Demo General Insurance
headline: "₹5 lakh family floater · 1 yr"
default_sum_insured_inr: 500000
indicative_annual_premium_inr: 14200
currency: INR
category: Family health
proposal_form_fields:
  - { key: age, label: Age (proposer), default: "" }
  - { key: occupation, label: Occupation, default: "" }
  - { key: members, label: Members to insure, default: "" }
  - { key: tobacco_use, label: Tobacco / smoking (any member), default: "No", options: ["No", "Yes"] }
  - { key: pre_existing_conditions, label: Existing illnesses (any member), default: "None" }
  - { key: regular_medication, label: Regular medication (any member), default: "None" }
  - { key: nominee, label: Nominee, default: "" }
customer_overview:
  en:
    - "Demo Family Health Shield v1.0 — family health insurance"
    - "Cover: ₹5 lakh a year for the whole family"
    - "Premium: ₹14,200 a year (GST extra)"
    - "Pays hospital bills when a member is admitted (not OPD)"
  hi:
    - "डेमो फ़ैमिली हेल्थ शील्ड v1.0 — परिवार का स्वास्थ्य बीमा"
    - "कवर: ₹5 लाख हर साल, पूरे परिवार के लिए"
    - "प्रीमियम: ₹14,200 हर साल (GST अलग)"
    - "अस्पताल में भर्ती होने पर बिल भरता है (OPD नहीं)"
  ta:
    - "டெமோ ஃபேமிலி ஹெல்த் ஷீல்ட் v1.0 — குடும்ப மருத்துவக் காப்பீடு"
    - "காப்பீடு: ஆண்டுக்கு ₹5 லட்சம், முழுக் குடும்பத்திற்கும்"
    - "பிரீமியம்: ஆண்டுக்கு ₹14,200 (GST தனி)"
    - "மருத்துவமனையில் அனுமதிக்கப்பட்டால் பில் செலுத்தப்படும் (OPD இல்லை)"
---

# Demo Family Health Shield v1.0 — Approved Policy Wording

> FICTIONAL product for the BimaSetu demo. Not a real insurance contract.

## [CL-1.1] Family Floater Sum Insured

- **Mandatory Checklist Item:** Yes (`point_id: family_cover`)
- **Short Label:** ₹5 lakh shared by family
- **Rule:** The ₹5 lakh sum insured is shared by all insured family members in a policy year (floater). It is not ₹5 lakh per person. Premium is ₹14,200 per year plus GST.
- **Common Misstatement:** Saying each family member separately gets ₹5 lakh.
- **Customer Summary (en):** ₹5 lakh per year, shared by the whole family (not per person)
- **Customer Summary (hi):** ₹5 लाख हर साल, पूरे परिवार के लिए मिलाकर (हर व्यक्ति के लिए अलग नहीं)
- **Customer Summary (ta):** ஆண்டுக்கு ₹5 லட்சம், முழுக் குடும்பத்திற்கும் சேர்த்து (ஒவ்வொருவருக்கும் தனியாக இல்லை)

## [CL-2.1] Pre-Existing Disease Waiting Period (36 Months)

- **Mandatory Checklist Item:** Yes (`point_id: ped_waiting`)
- **Short Label:** 3-year wait for old illness
- **Rule:** Illnesses that existed before the policy start (pre-existing diseases such as diabetes or hypertension) are covered only after 36 months of continuous coverage.
- **Wrong-Promise Trigger:** Saying an existing illness like sugar/diabetes or BP is covered from day one.
- **Customer Summary (en):** Illnesses you already have are covered only after 3 years
- **Customer Summary (hi):** पहले से मौजूद बीमारी 3 साल बाद ही कवर होगी
- **Customer Summary (ta):** ஏற்கனவே உள்ள நோய்களுக்கு 3 ஆண்டுகளுக்குப் பிறகே காப்பீடு

## [CL-2.2] Health Disclosure

- **Mandatory Checklist Item:** Yes (`point_id: health_disclosure`)
- **Short Label:** Health disclosure
- **Rule:** Every insured member's existing illnesses, regular medicines, tobacco use and past hospitalisations must be declared truthfully in the proposal form. Non-disclosure can lead to claim rejection.
- **Form Mismatch Check:** Compare spoken health details (sugar/diabetes, BP, medicines, smoking, surgeries) against the proposal form fields. Any conflict is a FORM_MISMATCH until the form is updated.
- **Form Fields:** pre_existing_conditions, regular_medication, tobacco_use
- **Customer Summary (en):** Tell us every illness and medicine truthfully — it protects your claim
- **Customer Summary (hi):** हर बीमारी और दवा की सही जानकारी दें — इससे क्लेम सुरक्षित रहता है
- **Customer Summary (ta):** எல்லா நோய்களையும் மருந்துகளையும் உண்மையாகச் சொல்லுங்கள் — அது உங்கள் க்ளெய்மைப் பாதுகாக்கும்

## [CL-3.1] Room Rent Limit & Co-pay

- **Mandatory Checklist Item:** Yes (`point_id: room_rent_copay`)
- **Short Label:** Room rent limit & co-pay
- **Rule:** Room rent is covered up to 1% of the sum insured per day (₹5,000/day). Choosing a costlier room reduces all related bills proportionately. Members aged 60+ pay a 10% co-payment on every claim.
- **Customer Summary (en):** Room rent up to ₹5,000/day; 10% co-pay for members above 60
- **Customer Summary (hi):** कमरे का किराया ₹5,000/दिन तक; 60+ उम्र पर 10% खुद देना होगा
- **Customer Summary (ta):** அறை வாடகை நாளுக்கு ₹5,000 வரை; 60 வயதுக்கு மேல் 10% நீங்களே செலுத்த வேண்டும்

## [CL-4.1] OPD & Medicines Not Covered

- **Mandatory Checklist Item:** Yes (`point_id: opd_not_covered`)
- **Short Label:** OPD not covered
- **Rule:** Outpatient (OPD) consultations, pharmacy medicines bought without hospitalisation, and routine diagnostics are NOT covered. Only in-patient hospitalisation (24 hours+) and listed day-care procedures are covered.
- **Wrong-Promise Trigger:** Any statement that doctor visits, OPD, monthly medicines or tests are covered (such as "OPD, marundhu ellame cover aagum").
- **Customer Summary (en):** Doctor visits (OPD) and regular medicines are not covered
- **Customer Summary (hi):** OPD (डॉक्टर विज़िट) और रोज़ की दवाइयाँ कवर नहीं
- **Customer Summary (ta):** OPD (மருத்துவர் வருகை), வழக்கமான மருந்துகள் காப்பீட்டில் இல்லை

## [CL-5.1] Initial 30-Day Waiting Period

- **Mandatory Checklist Item:** Yes (`point_id: initial_waiting`)
- **Short Label:** First 30 days: accidents only
- **Rule:** Claims for illness in the first 30 days of the policy are not payable. Accidents are covered from day one.
- **Customer Summary (en):** First 30 days: only accidents are covered
- **Customer Summary (hi):** पहले 30 दिन सिर्फ़ दुर्घटना कवर होगी
- **Customer Summary (ta):** முதல் 30 நாட்கள் விபத்துக்கு மட்டுமே காப்பீடு

## [CL-7.1] Cashless Claims

- **Mandatory Checklist Item:** No
- **Short Label:** Cashless claims
- **Rule:** Cashless treatment is available at network hospitals with pre-authorisation 48 hours before planned admission or within 24 hours of emergency admission. Reimbursement claims must be filed within 30 days of discharge.
