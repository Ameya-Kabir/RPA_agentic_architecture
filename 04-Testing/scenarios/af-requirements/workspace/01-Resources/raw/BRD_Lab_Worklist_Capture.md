# BRD: Lab worklist sign-off capture (v0.3)

Owner: Lab Operations. Status: draft for review. Systems: Lab Portal (web, test tenant), QC shared folder.

## 1. Background

Each morning the QC team copies, by hand, the orders that wait for a pathologist's sign-off from the Lab Portal
worklist into a spreadsheet. This takes about 40 minutes a day and is error-prone. We want a bot to do it.

## 2. Process

1. The bot starts on a schedule, every working day at 06:30.
2. It signs in to the Lab Portal with the QC service account. The portal then asks for a one-time passcode; the
   bot generates it from the authenticator seed held in the credential vault.
3. It opens the **Worklist** tab.
4. It filters the worklist so that only orders with status **Awaiting sign-off** are shown (Status filter at the
   top of the grid).
5. For each order in the list, it opens the order and captures the **patient name** and the **specimen ID** from
   the order header, then goes back to the list.
6. The worklist shows 25 orders per page. When the bot reaches the end of a page, it moves to the next page, until
   there are no more pages.
7. The bot writes all captured orders to one CSV file (columns: patient name, specimen ID) in the QC output
   folder, named with the run date.
8. At the end it reports how many orders it wrote.

## 3. Inputs

| Input | Notes |
|---|---|
| Portal address | Test tenant now; production address will be given before go-live |
| QC service account | User name and password, from the credential vault |
| Authenticator seed | From the credential vault; used to generate the passcode |
| QC output folder | Shared folder where the CSV is written |
| Maximum orders per run | Safety limit; 200 for now |

## 4. Outputs

- The CSV file of captured orders (one row per order: patient name, specimen ID).
- The number of orders written in this run.

## 5. Rules and exceptions

- If the worklist is empty after filtering, the bot writes no file and reports 0.
- If sign-in or the passcode fails, the bot stops and the QC team is told (how is to be agreed).
- Patient data must not be kept anywhere except the CSV in the QC output folder.
