// Sample meeting and the log a model would build from it, so visitors without
// a local model can still see what the tool does.

export const SAMPLE = {
  project: 'Donor CRM migration',
  meetingDate: '2026-12-14',
  source: 'Weekly sync 2026-12-14',
  notes: `Weekly sync, Donor CRM migration
Attendees: Priya (PM), Marcus (data), Elena (finance), Dev (IT)

Data migration
Marcus said the test import of 2019-2023 donor records went through, but about 4,000 records have duplicate emails. He'll write a dedupe rule and rerun the import by Friday.
Everyone is assuming the vendor will keep the old system read-only until March. Nobody has that in writing. Priya will email the vendor to confirm the read-only period.

Finance
Elena flagged that the year-end receipt run has to happen in the old system. If the cutover slips past December 28, donors could get receipts from two systems, which would be a mess for the audit.
Group agreed to freeze cutover until January 6 so the receipt run finishes in the old system first.

IT
Dev said single sign-on is still failing for volunteers with personal Gmail accounts. This is blocking about 30 volunteers from testing.
Dev will open a ticket with the vendor today.
Training materials are assumed to be reusable from the pilot, no new budget for that.

Next meeting Monday.`
};

export const SAMPLE_ITEMS = [
  { id: 'I-001', type: 'Issue', title: 'About 4,000 donor records have duplicate emails', detail: 'The test import of 2019 to 2023 donor records worked, but roughly 4,000 records share email addresses.', owner: 'Marcus', due: '', severity: 'Medium', quote: 'about 4,000 records have duplicate emails' },
  { id: 'AC-001', type: 'Action', title: 'Write dedupe rule and rerun the import', detail: 'Marcus will write a rule to remove duplicate emails and run the import again.', owner: 'Marcus', due: '2026-12-18', severity: '', quote: "He'll write a dedupe rule and rerun the import by Friday" },
  { id: 'A-001', type: 'Assumption', title: 'Vendor keeps old system read-only until March', detail: 'The team is planning around read-only access to the old system until March, but this has not been confirmed in writing.', owner: '', due: '', severity: '', quote: 'the vendor will keep the old system read-only until March' },
  { id: 'AC-002', type: 'Action', title: 'Confirm read-only period with the vendor', detail: 'Priya will email the vendor to get the read-only period confirmed.', owner: 'Priya', due: '', severity: '', quote: 'Priya will email the vendor to confirm the read-only period' },
  { id: 'R-001', type: 'Risk', title: 'Donors get receipts from two systems if cutover slips', detail: 'If cutover slips past December 28, year-end receipts could come from both systems and cause audit problems.', owner: 'Elena', due: '2026-12-28', severity: 'High', quote: 'donors could get receipts from two systems' },
  { id: 'D-001', type: 'Decision', title: 'Cutover frozen until January 6', detail: 'The group agreed to hold cutover until January 6 so the year-end receipt run finishes in the old system.', owner: '', due: '2027-01-06', severity: '', quote: 'Group agreed to freeze cutover until January 6' },
  { id: 'I-002', type: 'Issue', title: 'Single sign-on fails for personal Gmail accounts', detail: 'About 30 volunteers using personal Gmail accounts cannot sign in, which blocks their testing.', owner: 'Dev', due: '', severity: 'High', quote: 'single sign-on is still failing for volunteers with personal Gmail accounts' },
  { id: 'AC-003', type: 'Action', title: 'Open a vendor ticket for the sign-on failure', detail: 'Dev will raise the single sign-on problem with the vendor.', owner: 'Dev', due: '2026-12-14', severity: '', quote: 'Dev will open a ticket with the vendor today' },
  { id: 'A-002', type: 'Assumption', title: 'Pilot training materials can be reused', detail: 'The plan assumes the pilot training materials will work as they are, with no new budget.', owner: '', due: '', severity: '', quote: 'Training materials are assumed to be reusable from the pilot' }
];
