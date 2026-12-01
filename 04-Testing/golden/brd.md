# BRD: In-basket patient capture (golden sample, v0.1)

Owner: Sample Operations (invented). Status: draft for review. System: Sample Referral Portal (web, synthetic test
site; every name and number in it is invented).

## 1. Background

Each morning a coordinator opens the in-basket of the Sample Referral Portal, opens every waiting item one by one and
copies the patient details into a spreadsheet by hand. We want a bot to do it.

## 2. Process

1. The bot starts when someone runs it (manual start; no schedule for now).
2. It signs in to the portal with the service account. The portal then asks for a one-time code, which the bot
   enters.
3. It opens the in-basket.
4. It makes sure the in-basket list shows every status (no status filter) and orders the list by receipt date.
5. For each item in the list, it opens the item and captures the patient's name, date of birth and record number from
   the detail view, then goes back to the list.
6. It writes the captured patients to one CSV file, one row per item, with the columns patient name, date of birth and
   record number.
7. At the end it reports how many items it wrote.

## 3. Inputs

| Input | Notes |
|---|---|
| Portal address | The sample portal login page |
| Service account | User ID and password; secret, never stored in a file |
| One-time code | Secret, never stored in a file |
| Output file | Where the CSV is written |
| Maximum items per run | Safety limit; 50 for now |

## 4. Outputs

- The CSV file of captured patients (one row per item).
- The number of items written in this run.

## 5. Rules and exceptions

- If the in-basket is empty, there is nothing to do: the bot writes no file, reports 0 items and ends normally.
- If sign-in or the one-time code fails, the bot stops and reports that it could not sign in.
- Patient data must not be kept anywhere except the CSV file.
