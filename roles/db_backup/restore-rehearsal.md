# Rehearse an Artemis restore before the first course

Use a disposable installation with the university's planned Artemis configuration and a synthetic course. Record the Artemis version, PostgreSQL major version, database name and owner, the application data mounts, and the UID/GID used by Artemis. Allocate fresh database and storage destinations for a second installation. Isolate it from production DNS, SSO, SMTP, object stores, workers, and external integrations. Use internal test accounts and a build agent dedicated to the rehearsal.

## Grade a submission before the backup

**University installation with administrator passkeys.** Keep passkey enforcement enabled throughout the rehearsal.

1. Use a dedicated rehearsal HTTPS origin with a browser-trusted certificate. Configure Artemis with that origin and use the rehearsal hostname as its WebAuthn relying party ID. Register a rehearsal administrator passkey, obtain Super Admin approval if required, and sign in with the approved passkey. Keep the authenticator available for the restore. [Artemis passkey setup](https://docs.artemis.tum.de/admin/production-setup/security/#passkey-authentication)
2. As the rehearsal administrator, create a course and assign separate rehearsal accounts as instructor and student. As the instructor, create a programming exercise with automated tests, enable the online editor and release the exercise to the student. [Create a course](https://docs.artemis.tum.de/admin/courses/#creating-courses) · [Create a programming exercise](https://docs.artemis.tum.de/instructor/exercises/programming-exercise/create-an-exercise/)
3. As the rehearsal student, start the exercise and submit a passing solution in the online editor. Record the course and exercise IDs, the student repository, the graded commit hash and the grade. [Submit and review a programming exercise](https://docs.artemis.tum.de/student/exercises/programming-exercise/)

**Local development trial.** For a disposable trial already configured for password-only administration, run `node supporting_scripts/trial/verify-grading.mjs` from an Artemis checkout containing the [trial grading check](https://github.com/ls1intum/Artemis/tree/bd9677173d5daa6d81d9602de1727c5d0342eccd/supporting_scripts/trial). Use the loopback listener, port and internal test credentials from the trial guide. For a remote disposable trial, use a loopback SSH tunnel. Record the exercise ID, passing commit hash and grade.

## Create a recovery point

1. If the installation stores uploaded files, add a small course attachment and save its checksum.
2. Drain builds and stop the **rehearsal** application's writers, including workers, before taking the backups. Keep PostgreSQL and storage available. Independently scheduled database and file backups can capture different points in time. Include every configured repository, upload and file-storage path. Back up the deployment inventory, keys and configuration separately. The database dump contains no cluster-wide roles.
3. Run the installed database backup script with `-d` and the storage backup script with `-s`. Set distinct paths such as `/opt/backup-database.sh` and `/opt/backup-storage.sh` if the roles share a host. Record the resulting dump filename and Borg archive name together. Retain a protected copy of this pair outside the installation, along with access to the Borg repository, passphrase and recovery key. If the installation uses Valkey, capture its state as described below while the writers are still stopped. Restart the source installation after the whole recovery point is secure.

### Capture the two-host university build queue

The [university inventory](../../examples/university/README.md) uses Valkey RDB snapshots on the core with append-only persistence disabled. With both Artemis services stopped, use the core's local administrative account to create a synchronous snapshot. Check that `SAVE` returns `OK`.

```bash
valkey-cli --user admin --askpass SAVE
sudo valkey-check-rdb /var/lib/valkey/dump.rdb
sudo sha256sum /var/lib/valkey/dump.rdb
```

Copy the validated `dump.rdb` to protected off-host storage. Record its checksum with the database dump and Borg archive. Keep the encrypted inventory containing the application and admin ACL passwords with the recovery credentials. If you enabled append-only persistence, stop Valkey after draining the application and preserve its entire data directory, including the append-only manifest and all segments. Restore it with the source persistence configuration.

## Restore into empty destinations

Provision the recovery hosts with the same application and database versions. Keep Artemis stopped. Use the source database owner and the matching PostgreSQL client tools. Set `PGHOST`, `PGUSER`, `RESTORE_DB`, `ARTEMIS_DB_OWNER` and `DUMP` in a shell connected to the **rehearsal database server**. Supply credentials using the deployment's normal secret store. Pre-create the original database roles and use the source database encoding and locale.

```bash
set -euo pipefail
gzip -t "$DUMP"
createdb --template=template0 --owner="$ARTEMIS_DB_OWNER" "$RESTORE_DB"
gzip -dc "$DUMP" | psql -X --set=ON_ERROR_STOP=1 --single-transaction --dbname="$RESTORE_DB"
```

The database role produces a plain SQL dump compressed with gzip. Set the recovered Artemis datasource to this database.

On the recovery storage host, set `BORG_REPO` to the backup repository URL and `ARCHIVE` to the recorded archive. Use Borg 1.x, the same SSH identity and the corresponding passphrase supplied securely. Extract as a user able to restore the ownership and permissions.

```bash
set -euo pipefail
borg info "$BORG_REPO::$ARCHIVE"
restore_tree=$(mktemp -d)
(cd "$restore_tree" && borg extract --numeric-ids "$BORG_REPO::$ARCHIVE")
```

Borg stores the source directory inside the archive. For example, a backup of `/srv/artemis` extracts beneath `$restore_tree/srv/artemis`. Mount or copy **its contents** into the empty recovery data directory, preserving ownership and permissions. Check that the Artemis service account can read and write its repositories and uploads. Reconnect any additional restored mounts before starting the application and its dedicated worker.

For the two-host university deployment, provision Valkey on the isolated recovery core with the source version and encrypted inventory. Give both recovered Artemis nodes the recovery core's private address and matching application credential. Keep the admin credential on the core. With both Artemis services still stopped, stop `valkey-server` on the recovery core. Verify the snapshot against the recorded checksum, then install it in the fresh Valkey data directory and test the authenticated connection.

```bash
sudo install -o valkey -g valkey -m 0600 "$RECOVERED_RDB" /var/lib/valkey/dump.rdb
sudo valkey-check-rdb /var/lib/valkey/dump.rdb
sudo systemctl start valkey-server
valkey-cli --user artemis --askpass PING
```

Expect `PONG`. Start the recovered Artemis core and its dedicated worker, and confirm the worker has registered before submitting a build.

## Prove the course can be taught again

1. For the browser rehearsal, route the original rehearsal HTTPS origin to the isolated recovery core using rehearsal DNS or a local hosts entry. Preserve its trusted certificate and RP ID. Open a fresh browser session, sign in with the same approved administrator passkey, and confirm you can access the original course. As the same student, open the recorded exercise and check the prior commit and grade. Submit another passing change to the existing student repository. Verify a new automatic result for the **new commit hash**.
2. For the local development trial, point the grading check at the recovered loopback listener and run `node supporting_scripts/trial/verify-grading.mjs --exercise-id "$EXERCISE_ID"`. Verify the original grade and a fresh passing grade on the restored exercise.
3. If you saved an attachment, download it from the restored course and compare its checksum. Record the recovery point, exercise ID, both graded commits and results, elapsed recovery time, and any manual fixes. Repeat after changing the backup layout or upgrading PostgreSQL. Protect the rehearsal and its backups according to the university's retention policy.
