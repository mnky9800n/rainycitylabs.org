# Rainy City Labs Staff Survey

Anonymous Google Form for current and former employees of troubled teen industry facilities, with an optional final section for follow-up interviews.

## Setup in Google Drive

1. Open [script.google.com](https://script.google.com/) while signed into the Google account that owns your Drive.
2. Click **New project** and paste the contents of [create_staff_survey.gs](create_staff_survey.gs).
3. Save the project and click **Run** on `createRainyCityStaffSurvey`.
4. Approve the Google Forms and Google Sheets permissions when prompted.
5. Check the Execution Log for the Form edit URL, the public Form URL, the embed URL, the linked Google Sheet URL in your Drive, and the `entry.*` field IDs if you want to wire a custom HTML form on `rainycitylabs.org`.

## Anonymity safeguards

The script configures the Google Form to protect respondents by default.

- `setCollectEmail(false)` keeps email collection off.
- `setRequireLogin(false)` and `setLimitOneResponsePerUser(false)` let people submit without signing into Google.
- `setAllowResponseEdits(false)` and `setPublishingSummary(false)` keep responses private and unlinkable.
- No file-upload field is included, because Google Forms file uploads force respondents to sign in with a Google account.
- Every question is optional so respondents can skip any detail that might identify them.

## Survey outline

### Intro

Rainy City Labs documents how the troubled teen industry works, including who ran facilities, what happened inside them, what abuses occurred, and how programs were funded.

Responses are anonymous by default. This form does not collect your email address or require a Google account. Every question is optional, so skip anything you prefer not to answer. Do not write your own name in open-text answers unless you want to, and avoid identifying minor residents by name.

If you are open to a follow-up interview, you can leave contact information in the final section.

### Section 1 Facility and role

1. **Facility name(s)** (Short answer, optional)
   Include former names or parent company names if you know them.
2. **State or country where the facility operated** (Short answer, optional)
   City and state if you are comfortable sharing it.
3. **Program type** (Checkboxes + Other, optional)
   Residential treatment center (RTC), Therapeutic boarding school, Wilderness therapy program, Ranch or behavior modification camp, Group home, Acute psychiatric or locked youth unit, Youth transport or escort company, Educational consultant or placement agency, Other.
4. **Years you worked there** (Short answer, optional)
   An approximate range is fine (for example, 2016 to 2019).
5. **Your role(s)** (Checkboxes + Other, optional)
   Direct care or floor staff (youth counselor, shift staff, field guide), Therapist, social worker, or clinical staff, Nurse, physician, or medical staff, Teacher or academic staff, Admissions, marketing, or intake, Program director, manager, or executive, Security or transport staff, Operations, kitchen, or maintenance, Other.
6. **Approximate total time you worked in the industry** (Multiple choice, optional)
   Less than 6 months, 6 months to 1 year, 1 to 3 years, 3 to 5 years, More than 5 years.

### Section 2 Hiring, training, and staffing

7. **What qualifications or training were required before working directly with youth?** (Checkboxes + Other, optional)
   Background check, First aid or CPR, Physical restraint certification (such as CPI, Handle With Care, or SCM), Clinical or teaching license, Written policies on mandatory abuse reporting, Little or no formal training before starting, Other.
8. **How would you describe staffing levels and working conditions?** (Paragraph, optional)
   Turnover, staff-to-youth ratios, overnight coverage, pay, or pressure from management.
9. **Did owners, directors, or staff move from other youth programs or reopen under a new name?** (Paragraph, optional)
   List parent companies, sister facilities, or earlier program names if you know them.

### Section 3 Practices and reported abuses

10. **Which practices did you witness or know about directly at this facility?** (Checkboxes + Other, optional)
    Physical restraints or prone holds, Solitary confinement, isolation, or prolonged seclusion, Chemical restraint or heavy psychotropic medication, Physical abuse or violence against youth, Sexual abuse, grooming, or inappropriate staff-youth contact, Denial of medical or mental health care, Food, water, sleep, or bathroom restriction, Forced labor or unpaid physical work, Verbal humiliation, attack therapy, or peer-enforced punishment, Monitoring, censoring, or blocking communication with parents or attorneys, Preventing youth from reporting abuse to hotlines or state inspectors, Student runaways, serious injuries, suicide attempts, or deaths, None of the above, Other.
11. **What happened inside the facility that people outside do not see?** (Paragraph, optional)
    Concrete incidents, daily routines, or policies you observed directly. Approximate dates and staff roles help verify patterns.
12. **Were state inspectors, licensing agencies, police, or child protective services ever notified?** (Multiple choice, optional)
    Yes, and they intervened or cited the facility; Yes, and little or nothing changed; Management or staff discouraged or blocked reports; No, nothing was reported to my knowledge; Unsure.
13. **If inspections or investigations happened, how did management prepare or respond?** (Paragraph, optional)
    For example, advance warnings, coaching youth before visits, altering logs, or firing staff who spoke up.

### Section 4 Funding and business operations

14. **How were youth placements paid for at this facility?** (Checkboxes + Other, optional)
    Private family tuition, Public school districts (IEP or out-of-district placements), Medicaid or state foster care and juvenile justice contracts, Private health insurance, Educational consultant referrals, Unsure, Other.
15. **What do you know about how the facility recruited families, billed payers, or cut costs?** (Paragraph, optional)
    Admissions scripts, referral fees, private equity ownership, billing practices, or pressure to keep beds full.

### Section 5 Documents and additional notes

16. **Do you have or know where to find records (handbooks, schedules, memos, or filings) that corroborate what happened?** (Multiple choice, optional)
    Yes, and I am willing to discuss sharing them; Yes, but I am not ready to share them now; No.
17. **Anything else Rainy City Labs should investigate about this facility or the industry?** (Paragraph, optional)

### Section 6 Optional follow-up interview

Leave this entire section blank to remain completely anonymous. If you are open to a confidential follow-up interview with John M. Aiken at Rainy City Labs, share whichever contact method feels safest.

18. **Would you be open to a follow-up interview?** (Multiple choice, optional)
    Yes, on background (not quoted by name); Yes, on the record (may be quoted by name); Yes, undecided on attribution (discuss first); No, keep my response anonymous only.
19. **Preferred name or alias** (Short answer, optional)
20. **Contact method (Signal, ProtonMail, email, or phone)** (Short answer, optional)
    Use whatever channel feels safest. A Signal username or encrypted email is welcome.
21. **Best times or safety notes for reaching you** (Short answer, optional)
    For example, time zone, do not call during work hours, or message first.

## Plugging into rainycitylabs.org

After running `create_staff_survey.gs`, you can connect the Google Form to `rainycitylabs.org` in one of three ways.

1. Link directly to the public Google Form URL from a button or section on `index.html`.
2. Embed the form on a dedicated `/survey/` page using the `?embedded=true` iframe URL printed by the script.
3. Build a custom HTML form on `rainycitylabs.org` that POSTs straight to the Google Form `formResponse` endpoint using the `entry.*` IDs printed by the script, keeping all responses in your Google Sheet without showing the Google Forms theme.
