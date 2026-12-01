# BRD: Seedbank parcel arrivals confirmation

Owner: Depot Operations (process owner Marisol, depot operations lead). Invented example for the automation factory.

## 1. Background

The Tidewell Seed Exchange runs a depot console (`https://tidewell.example.test/depot/`) where each depot sees the
seed parcels that growers have sent to it. Every parcel that arrives must be confirmed in the console the same day,
and its germination grade noted for the stock report. Today a depot clerk opens each parcel by hand.

The console is an older web application built from inline frames: a navigation pane on the left (`twNav`), a work
pane on the right (`twWork`), and inside the work pane a detail pane (`twDetail`) that shows one parcel at a time.

## 2. What the bot must do

1. Sign in to the depot console with the depot operator service account. The account is held in the IT credential
   store; nobody types it into a script or a file.
2. If the console rejects the sign-in, stop: no parcel may be touched. The run is a failure.
3. Open **Arrivals** in the navigation pane, choose the depot (one depot per run), and press **Find parcels**. The
   console shows a loading banner while it searches.
4. If the console says there are no parcels for the depot, the run ends normally with nothing confirmed.
5. Otherwise, for each parcel in the arrivals list: open it, read its germination grade, press **Mark received**, and
   wait until the parcel state shows `Received`. Then go back to the arrivals list.
6. A run must not confirm more parcels than the safety limit (default 40). If the list holds more, the run stops
   before it touches any parcel and the depot lead looks at it by hand.
7. At the end the run reports how many parcels it confirmed and the grade of each one (to the job log of the
   scheduler, as counts and grades only).

## 3. Rules

- Any failure after sign-in stops the run and is reported as a failure that names where it stopped. Error messages
  and logs never contain the operator account, the password, or parcel data.
- The console is slow at month end: a page can take up to 30 seconds. A button that is briefly covered or redrawn may
  be pressed again, at most three times in all.
- The console signs a session out after 15 minutes of inactivity; a run that meets an expired session fails and is
  run again by the scheduler.

## 4. Run environment

The bot runs on the depot automation server from the IT job scheduler, once each afternoon. Java 17 is installed
there. The scheduler passes the depot code, the console address and the safety limit; the credential store puts the
operator account into the job's environment.
