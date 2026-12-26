// SPDX-License-Identifier: LicenseRef-MITNC-1.0
// Copyright (c) 2026 Rainy City Labs (John M. Aiken)
//
// Creates the Rainy City Labs Staff Survey Google Form and a linked
// Google Sheet in your Google Drive.
//
// Usage:
// 1. Open https://script.google.com/ and create a new project.
// 2. Paste this file, save, and run createRainyCityStaffSurvey().
// 3. Read the Execution Log for the Form URL, Sheet URL, embed URL,
//    and entry.* IDs for optional custom HTML integration.

function createRainyCityStaffSurvey() {
  const form = FormApp.create('Rainy City Labs Staff Survey');

  form.setTitle('Rainy City Labs Staff Survey');
  form.setDescription(
    'Rainy City Labs is an independent research organization documenting the troubled teen industry, ' +
    'including who ran facilities, what happened inside them, what abuses occurred, and how programs were funded.\n\n' +
    'This survey is anonymous by default. It does not collect your email address or require a Google account. ' +
    'Every question is optional, so skip anything you do not want to answer. ' +
    'Do not write your own name in open-text boxes unless you want to, and avoid identifying minor residents by name.\n\n' +
    'If you are open to a follow-up interview, you can leave contact information in the final section.'
  );

  // Anonymity and privacy settings
  form.setCollectEmail(false);
  form.setRequireLogin(false);
  form.setLimitOneResponsePerUser(false);
  form.setAllowResponseEdits(false);
  form.setShowLinkToRespondAgain(false);
  form.setPublishingSummary(false);
  form.setProgressBar(true);
  form.setConfirmationMessage(
    'Thank you for submitting this form. Your response has been recorded. ' +
    'If you left contact information for a follow-up interview, John M. Aiken at Rainy City Labs will reach out using your preferred method.'
  );

  // Link directly to a new Google Sheet in Drive
  const sheet = SpreadsheetApp.create('Rainy City Labs Staff Survey Responses');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getId());

  const trackedItems = [];

  function addText(title, helpText) {
    const item = form.addTextItem().setTitle(title).setRequired(false);
    if (helpText) item.setHelpText(helpText);
    trackedItems.push({ type: 'text', title: title, item: item });
    return item;
  }

  function addParagraph(title, helpText) {
    const item = form.addParagraphTextItem().setTitle(title).setRequired(false);
    if (helpText) item.setHelpText(helpText);
    trackedItems.push({ type: 'paragraph', title: title, item: item });
    return item;
  }

  function addCheckboxes(title, choices, allowOther, helpText) {
    const item = form.addCheckboxItem()
      .setTitle(title)
      .setChoiceValues(choices)
      .showOtherOption(Boolean(allowOther))
      .setRequired(false);
    if (helpText) item.setHelpText(helpText);
    trackedItems.push({ type: 'checkbox', title: title, item: item, sample: choices[0] });
    return item;
  }

  function addMultipleChoice(title, choices, allowOther, helpText) {
    const item = form.addMultipleChoiceItem()
      .setTitle(title)
      .setChoiceValues(choices)
      .showOtherOption(Boolean(allowOther))
      .setRequired(false);
    if (helpText) item.setHelpText(helpText);
    trackedItems.push({ type: 'mc', title: title, item: item, sample: choices[0] });
    return item;
  }

  // Section 1: Facility and role
  form.addSectionHeaderItem()
    .setTitle('Facility and role')
    .setHelpText('If you worked at more than one facility, focus on one per submission or note the others in the text fields.');

  addText(
    'Facility name(s)',
    'Include former names or parent company names if you know them.'
  );

  addText(
    'State or country where the facility operated',
    'Include city and state if you are comfortable sharing it.'
  );

  addCheckboxes(
    'Program type',
    [
      'Residential treatment center (RTC)',
      'Therapeutic boarding school',
      'Wilderness therapy program',
      'Ranch or behavior modification camp',
      'Group home',
      'Acute psychiatric or locked youth unit',
      'Youth transport or escort company',
      'Educational consultant or placement agency'
    ],
    true,
    'Select all that apply.'
  );

  addText(
    'Years you worked there',
    'An approximate range is fine (for example, 2016 to 2019).'
  );

  addCheckboxes(
    'Your role(s)',
    [
      'Direct care or floor staff (youth counselor, shift staff, field guide)',
      'Therapist, social worker, or clinical staff',
      'Nurse, physician, or medical staff',
      'Teacher or academic staff',
      'Admissions, marketing, or intake',
      'Program director, manager, or executive',
      'Security or transport staff',
      'Operations, kitchen, or maintenance'
    ],
    true,
    'Select all that apply.'
  );

  addMultipleChoice(
    'Approximate total time you worked in the industry',
    [
      'Less than 6 months',
      '6 months to 1 year',
      '1 to 3 years',
      '3 to 5 years',
      'More than 5 years'
    ],
    false
  );

  // Section 2: Hiring, training, and staffing
  form.addPageBreakItem()
    .setTitle('Hiring, training, and staffing');

  addCheckboxes(
    'What qualifications or training were required before working directly with youth?',
    [
      'Background check',
      'First aid or CPR',
      'Physical restraint certification (such as CPI, Handle With Care, or SCM)',
      'Clinical or teaching license',
      'Written policies on mandatory abuse reporting',
      'Little or no formal training before starting'
    ],
    true,
    'Select all that apply.'
  );

  addParagraph(
    'How would you describe staffing levels and working conditions?',
    'Turnover, staff-to-youth ratios, overnight coverage, pay, or pressure from management.'
  );

  addParagraph(
    'Did owners, directors, or staff move from other youth programs or reopen under a new name?',
    'List parent companies, sister facilities, or earlier program names if you know them.'
  );

  // Section 3: Practices and reported abuses
  form.addPageBreakItem()
    .setTitle('Practices and reported abuses');

  addCheckboxes(
    'Which practices did you witness or know about directly at this facility?',
    [
      'Physical restraints or prone holds',
      'Solitary confinement, isolation, or prolonged seclusion',
      'Chemical restraint or heavy psychotropic medication',
      'Physical abuse or violence against youth',
      'Sexual abuse, grooming, or inappropriate staff-youth contact',
      'Denial of medical or mental health care',
      'Food, water, sleep, or bathroom restriction',
      'Forced labor or unpaid physical work',
      'Verbal humiliation, attack therapy, or peer-enforced punishment',
      'Monitoring, censoring, or blocking communication with parents or attorneys',
      'Preventing youth from reporting abuse to hotlines or state inspectors',
      'Student runaways, serious injuries, suicide attempts, or deaths',
      'None of the above'
    ],
    true,
    'Select all that apply.'
  );

  addParagraph(
    'What happened inside the facility that people outside do not see?',
    'Concrete incidents, daily routines, or policies you observed directly. Approximate dates and staff roles help verify patterns.'
  );

  addMultipleChoice(
    'Were state inspectors, licensing agencies, police, or child protective services ever notified?',
    [
      'Yes, and they intervened or cited the facility',
      'Yes, and little or nothing changed',
      'Management or staff discouraged or blocked reports',
      'No, nothing was reported to my knowledge',
      'Unsure'
    ],
    false
  );

  addParagraph(
    'If inspections or investigations happened, how did management prepare or respond?',
    'For example, advance warnings, coaching youth before visits, altering logs, or firing staff who spoke up.'
  );

  // Section 4: Funding and business operations
  form.addPageBreakItem()
    .setTitle('Funding and business operations');

  addCheckboxes(
    'How were youth placements paid for at this facility?',
    [
      'Private family tuition',
      'Public school districts (IEP or out-of-district placements)',
      'Medicaid or state foster care and juvenile justice contracts',
      'Private health insurance',
      'Educational consultant referrals',
      'Unsure'
    ],
    true,
    'Select all that apply.'
  );

  addParagraph(
    'What do you know about how the facility recruited families, billed payers, or cut costs?',
    'Admissions scripts, referral fees, private equity ownership, billing practices, or pressure to keep beds full.'
  );

  // Section 5: Documents and additional notes
  form.addPageBreakItem()
    .setTitle('Documents and additional notes')
    .setHelpText('File uploads are disabled on this form because Google Forms requires a Google sign-in to upload files.');

  addMultipleChoice(
    'Do you have or know where to find records (handbooks, schedules, memos, or filings) that corroborate what happened?',
    [
      'Yes, and I am willing to discuss sharing them',
      'Yes, but I am not ready to share them now',
      'No'
    ],
    false
  );

  addParagraph(
    'Anything else Rainy City Labs should investigate about this facility or the industry?'
  );

  // Section 6: Optional follow-up interview
  form.addPageBreakItem()
    .setTitle('Optional follow-up interview')
    .setHelpText(
      'Leave this entire section blank to remain completely anonymous. ' +
      'If you are open to a confidential follow-up interview with John M. Aiken at Rainy City Labs, ' +
      'share whichever contact method feels safest.'
    );

  addMultipleChoice(
    'Would you be open to a follow-up interview?',
    [
      'Yes, on background (not quoted by name)',
      'Yes, on the record (may be quoted by name)',
      'Yes, undecided on attribution (discuss first)',
      'No, keep my response anonymous only'
    ],
    false
  );

  addText('Preferred name or alias');

  addText(
    'Contact method (Signal, ProtonMail, email, or phone)',
    'Use whatever channel feels safest. A Signal username or encrypted email is welcome.'
  );

  addText(
    'Best times or safety notes for reaching you',
    'For example, time zone, do not call during work hours, or message first.'
  );

  const editUrl = form.getEditUrl();
  const publishedUrl = form.getPublishedUrl();
  const embedUrl = publishedUrl.replace(/\/viewform(\?.*)?$/, '/viewform?embedded=true');
  const postUrl = publishedUrl.replace(/\/viewform(\?.*)?$/, '/formResponse');

  Logger.log('Form Edit URL: ' + editUrl);
  Logger.log('Public Form URL: ' + publishedUrl);
  Logger.log('Embed iframe URL: ' + embedUrl);
  Logger.log('Direct POST URL: ' + postUrl);
  Logger.log('Response Sheet URL: ' + sheet.getUrl());

  // Extract entry.<id> keys so a custom HTML form on rainycitylabs.org can POST to Google Forms
  try {
    const sampleResponse = form.createResponse();
    trackedItems.forEach(function (entry, idx) {
      const marker = 'FIELD_' + idx;
      if (entry.type === 'text') {
        sampleResponse.withItemResponse(entry.item.createResponse(marker));
      } else if (entry.type === 'paragraph') {
        sampleResponse.withItemResponse(entry.item.createResponse(marker));
      } else if (entry.type === 'mc') {
        sampleResponse.withItemResponse(entry.item.createResponse(entry.sample));
      } else if (entry.type === 'checkbox') {
        sampleResponse.withItemResponse(entry.item.createResponse([entry.sample]));
      }
    });

    const prefilledUrl = sampleResponse.toPrefilledUrl();
    const query = prefilledUrl.split('?')[1] || '';
    const pairs = query.split('&').filter(function (p) {
      return p.indexOf('entry.') === 0;
    });

    const entryMap = {};
    pairs.forEach(function (pair, idx) {
      const key = pair.split('=')[0];
      if (trackedItems[idx]) {
        entryMap[key] = trackedItems[idx].title;
      }
    });
    Logger.log('Entry IDs (JSON): ' + JSON.stringify(entryMap, null, 2));
  } catch (err) {
    Logger.log('Could not extract entry IDs automatically: ' + err.message);
  }
}
