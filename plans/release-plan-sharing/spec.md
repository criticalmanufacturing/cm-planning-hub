# Share Release Plans with Other Users

## Why

Release Plan boards are private to their owner, so colleagues collaborate
through screenshots or by rebuilding the plan. The owner needs to give other
Planning Hub users access to a board. Issue: #27.

## What Changes?

- **New:** the owner shares a plan with registered users, as **Read only** or
  **Full access**, from the saved plans list and from the board.
- **New:** the owner sees who has access to a plan and can revoke it.
- **New:** read-only mode of the board.
- **Changed:** the saved plans list shows only the user's own plans → it also
  shows the plans shared with them, marked with a badge and the access level.
- **Changed:** a plan can have no owner, and is then visible to everyone →
  every plan has an owner.
- **Changed:** deleting a user from the database keeps their plans without an
  owner → it deletes their plans too.
- **Removed:** the rules for plans without an owner (no such plans remain).
- **Removed:** the `AUTH_ENABLED` setting and the fixed "Local developer" identity
  it returned (every plan needs a real signed-in user).

## Goals / Non-Goals

**Goals**

- Let several people view or edit the same stored plan, controlled by its owner.
- Enforce access on the server, not only in the interface.

**Non-Goals**

- New MCP tools, or access to shared plans through the existing ones.
- Notifications (email or in-app) when a plan is shared.
- A recipient removing themselves from a shared plan.
- Transferring ownership.
- Sharing with groups, or with people who have never signed in to the hub.
- Live collaboration or merging of simultaneous edits: the last save wins.
- Marking the owner's own plans as shared in their list.

## Decisions

- **Ownership:** every plan has exactly one owner, who never changes. The
  issue's rule for unowned (legacy) boards is replaced by this one.
- **Existing plans without an owner:** the upgrade stops with a clear error and
  changes nothing (rejected: deleting them or assigning them automatically).
- **Sign-in is always required:** there is no setting to turn it off, so running
  the app locally also needs the OIDC settings (rejected: keeping
  `AUTH_ENABLED=false`, either with a stored local user or without any user).
- **Test user:** "Local developer" exists only in the automated tests, which
  create it to stand in for the signed-in user. The product never creates it,
  returns it or refers to it.
- **Deleting a user:** deletes their plans, also for the people they were shared
  with (rejected: blocking the deletion).
- **MCP:** the list, get and update tools work only on plans the token's user
  owns. This replaces the issue's criterion that they include shared plans. A
  shared plan answers as not found, also with Full access.
- **Level per share:** one level applies to all the users selected in one share
  action (rejected: one level per user). Read only is the default.
- **Changing a level:** the owner revokes access and shares again. The
  "Shared with" tab only revokes, and users who already have access aren't
  suggested in the search.
- **User search:** starts at 2 characters and returns at most 10 users, so the
  full directory is never listed at once.
- **Badge:** generic "Shared with you" plus the level, without the owner's name.
- **After sharing:** the modal closes and a confirmation message appears.
- **Revoking:** asks for confirmation.
- **Refusals:** a user without access gets "not found", so the plan's existence
  isn't revealed. A user with access who tries something their level doesn't
  allow gets "forbidden", with the reason.
- **Last modified date:** sharing and revoking don't change it.

## Requirements

### R1: Every plan has an owner

**Reason:** sharing needs one person who controls access to each plan.

#### S1: Plans of other users stay private

- **GIVEN** a plan that isn't shared with a user
- **WHEN** that user lists, opens, updates or deletes plans
- **THEN** the plan isn't in their list, and any request for it answers as not
  found

#### S2: Upgrade with plans without an owner

- **GIVEN** the database holds plans without an owner
- **WHEN** the new version starts and upgrades the database
- **THEN** the server doesn't start, and the error says how many plans have no
  owner and that they must be assigned or deleted first
- **AND** no data is changed

#### S3: Deleting a user

- **GIVEN** a user who owns plans, some of them shared
- **WHEN** the user is deleted from the database
- **THEN** their plans are deleted and disappear for everyone

### R2: Local developer user when authentication is off

**Removed**, with S4, S5 and S6: a local user must not exist in the product, only
in the tests. Replaced by R10.

### R3: Share a plan

**Reason:** the owner decides who can see the plan.

#### S7: Open the Share modal

- **GIVEN** the owner of a plan
- **WHEN** they click **Share** in the plan's row or in the board toolbar
- **THEN** a modal opens on its first tab, **Share**, with a search field, no
  selected users and Read only as the level

#### S8: Search for users

- **GIVEN** the Share tab is open
- **WHEN** the owner types at least 2 characters
- **THEN** a panel suggests at most 10 registered users whose name or email
  contains the text, ignoring case, each with their name and, below it in a
  smaller font, their email
- **AND** the owner, users who already have access and users already selected
  aren't suggested

#### S9: No suggestions

- **GIVEN** the Share tab is open
- **WHEN** the text matches nobody
- **THEN** the panel says that no users were found

#### S10: Select and remove users

- **GIVEN** suggestions are shown
- **WHEN** the owner chooses a user, with the mouse or the keyboard
- **THEN** the user is added to the selected users and the search is cleared
- **AND** clicking the X next to a selected user's name removes them

#### S11: Share succeeds

- **GIVEN** one or more users are selected
- **WHEN** the owner clicks **Share**
- **THEN** all of them get the chosen level, the modal closes and a confirmation
  message appears
- **AND** the plan's last modified date and board don't change

#### S12: Nobody selected

- **GIVEN** no user is selected
- **WHEN** the owner looks at the **Share** button
- **THEN** it is disabled

#### S13: Share fails

- **GIVEN** users are selected
- **WHEN** the share is rejected or the server can't be reached
- **THEN** the modal stays open with the selection and shows the error
- **AND** nobody was given access

#### S14: Invalid share request

- **GIVEN** the owner of a plan
- **WHEN** a request shares it with nobody, with the owner, with an unknown user
  or with an unknown level
- **THEN** it is rejected with a message per problem and nobody is given access

### R4: Choose the access level

**Reason:** some people only follow the plan, others work on it.

#### S15: Level toggles

- **GIVEN** the Share tab is open
- **WHEN** the owner turns on **Full access**
- **THEN** **Read only** turns off, and the other way round: exactly one is on

### R5: Shared plans in the list

**Reason:** recipients must find the plans shared with them and know what they
can do.

#### S16: Recipient's list

- **GIVEN** a plan was shared with a user
- **WHEN** they open the saved plans list
- **THEN** the plan appears among their own, with a "Shared with you" badge and
  "Read only" or "Can edit"
- **AND** the list is still 10 per page, ordered by last modified date, and the
  total includes shared plans

#### S17: Owner-only actions

- **GIVEN** a plan shared with a user, at any level
- **WHEN** they see it in the list or on the board
- **THEN** Share and Delete aren't shown for it

#### S18: Owner-only actions are enforced

- **GIVEN** a plan shared with a user, at any level
- **WHEN** they send a request to delete it, share it, search users for it, list
  who has access or revoke access
- **THEN** the request is refused as forbidden and nothing changes

### R6: Read-only access

**Reason:** a plan can be shown to others without risk of changes.

#### S19: Browse a read-only board

- **GIVEN** a plan shared as Read only
- **WHEN** the user opens it
- **THEN** a notice says the board is read only
- **AND** they can use the board, table and flipped views, zoom, filters, work
  item details and Export PNG

#### S20: Changes are not possible

- **GIVEN** a read-only board is open
- **WHEN** the user tries to change it
- **THEN** drag-and-drop, moving, renaming, dates, adding or deleting milestones
  and flags, the Releases/Sprints switch, the table's milestone selection,
  renaming the plan, Azure DevOps sync, Save and Autosave are hidden or disabled
- **AND** leaving the board never warns about unsaved changes

#### S21: Update is refused

- **GIVEN** a plan shared as Read only
- **WHEN** the user sends an update request for it
- **THEN** it is refused as forbidden, saying access is read only, and the plan
  is unchanged

### R7: Full access

**Reason:** colleagues must be able to work on the same plan.

#### S22: Edit a shared plan

- **GIVEN** a plan shared with Full access
- **WHEN** the user changes the board, its name or its milestones, and saves or
  autosaves
- **THEN** the same plan is updated, still belongs to its owner, and the owner
  and everyone with access see the change when they next open it

#### S23: Sync uses the user's own credentials

- **GIVEN** a plan shared with Full access
- **WHEN** the user syncs it from Azure DevOps
- **THEN** the sync uses the PAT that user saved for the project
- **AND** when they saved none, it fails with the usual message to add the
  project in Settings, and never uses the owner's PAT

#### S24: Access lowered while editing

- **GIVEN** a user edits a plan with Full access, and the owner changes them to
  Read only by revoking and sharing again
- **WHEN** the user's next save is refused
- **THEN** an error says access is now read only, the unsaved changes are
  discarded and the saved plan is reloaded in read-only mode

### R8: See and revoke access

**Reason:** the owner stays in control of who can use the plan.

#### S25: "Shared with" tab

- **GIVEN** a plan shared with some users
- **WHEN** the owner opens the **Shared with** tab
- **THEN** it lists each user's name, email and access level, ordered by name

#### S26: Not shared yet

- **GIVEN** a plan shared with nobody
- **WHEN** the owner opens the **Shared with** tab
- **THEN** it says the plan isn't shared with anyone

#### S27: Revoke access

- **GIVEN** a user in the **Shared with** tab
- **WHEN** the owner removes them and confirms
- **THEN** they disappear from the tab, the plan leaves their list and any later
  request they make for it answers as not found
- **AND** cancelling the confirmation changes nothing

#### S28: Access revoked while editing

- **GIVEN** a user has a shared plan open with unsaved changes
- **WHEN** their access is revoked and the next save answers not found
- **THEN** an error says the plan is no longer available and the saved plans
  list is shown

#### S29: Already revoked

- **GIVEN** the access was already revoked elsewhere
- **WHEN** the owner revokes it from an outdated list
- **THEN** an error is shown and the list is refreshed

### R9: MCP tools work on owned plans

**Reason:** agents must only touch plans that belong to their user.

#### S30: Shared plans are invisible to MCP

- **GIVEN** a plan shared with the token's user, at any level
- **WHEN** an agent lists plans, or gets or updates that plan
- **THEN** the plan isn't listed, and get and update answer not found

#### S31: Owned plans

- **GIVEN** a plan owned by the token's user and shared with others
- **WHEN** an agent lists, gets or updates it
- **THEN** the tools work as before, with the same results
- **AND** everyone with access sees the update when they next open the plan

### R10: Sign-in is always required

**Reason:** every plan and saved project belongs to a real user, so the app can't
work without one.

#### S32: No signed-in user

- **GIVEN** a request without a valid session (app) or bearer token (MCP)
- **WHEN** it reads or changes plans, saved projects or any other protected data
- **THEN** it is refused as not authenticated
- **AND** no setting of the server changes this

#### S33: Sign-in isn't configured

- **GIVEN** the OIDC settings, the session secret, the PAT encryption key or the
  public address are missing
- **WHEN** the server starts, in any environment
- **THEN** it doesn't start, and the error names each missing setting

#### S34: Setting left over from an earlier version

- **GIVEN** the environment still has `AUTH_ENABLED=false`
- **WHEN** the server starts and is used
- **THEN** the setting is ignored and sign-in is required
