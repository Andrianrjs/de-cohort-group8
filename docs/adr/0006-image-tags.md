# ADR-0006: Images in the course's Artifact Registry, tagged with build date and commit, two releases kept

- **Status:** accepted
- **Date:** 2026-11-18
- **Author:** Ugo Reboullet
- **Lesson:** L06

## Context

L06 packages our two jobs as images ([`ingestion/Dockerfile`](../../ingestion/Dockerfile),
[`transform/Dockerfile`](../../transform/Dockerfile)). L07 schedules them, so a
scheduler on another machine must pull a named build and get the same bytes
every time: a back-fill of last Tuesday must run last Tuesday's code. A tag that
can point at two builds makes that impossible, which is why `latest` is banned.

What we have to name and store, measured on 2026-11-18 (`docker images`,
linux/amd64):

| Image | Size on disk | Compressed in the registry |
| --- | --- | --- |
| `group8-ingestion` | 466 MB | 114 MB |
| `group8-transform` (dbt) | 1.37 GB | 289 MB |

Who pulls them: the three of us, the L07 scheduler, and the teaching team. All
have a Google account with a role on `data-engineering-i1`; nobody outside the
course needs them.

The teaching team already runs a Docker repository in our project,
`europe-west1-docker.pkg.dev/data-engineering-i1/dataeng`, shared by every group
(`group2-ingestion`, `group4-transform`, …). Our role on it lets us push and
move a tag (`uploadArtifacts`, `tags.update`, checked with
`testIamPermissions` on 2026-11-18) and nothing else: we cannot delete a tag
or a version, read or change its IAM policy, make its tags immutable or give it
a cleanup policy.

## Options considered

**Registry**

| Option | For | Against |
|---|---|---|
| Docker Hub (public) | Free; anyone pulls with no account | Public: anyone can read our code, our table and bucket names, and whatever a future mistake puts in a layer. Another account per member, outside the project. Every pull from GCP crosses the internet |
| Our own Artifact Registry repository | Private; settings ours (immutable tags, cleanup policy) | One more resource to create and pay for; the course already gives us one |
| **The course's `dataeng` repository (Artifact Registry)** | Private; same project, same region (`europe-west1`) as the bucket and BigQuery, so pulls from GCP are free; same Google sign-in as everything else; already exists | Shared: no immutable tags, no cleanup policy of ours, so both rules below are ours to keep by hand. Pricing: $0.100 per GiB-month above the free 0.5 GiB, billed to the course project |

**Tag**

| Option | For | Against |
|---|---|---|
| `latest` | Nothing to choose | Moves on every push; a build tagged only `latest` cannot be rolled back to. Banned |
| Date only (`2026-11-18`, the lesson's demo) | Readable; says how old a build is | Two builds the same day collide; says nothing about which code is inside |
| Git short SHA only (`a1b2c3d`) | Names the exact code | Unreadable: nobody knows which of two SHAs is newer |
| Semantic version (`1.4.0`) | Says what kind of change | Someone has to decide the number; nothing in the build checks it. Fits a library others depend on, not a job we run |
| **Date and commit (`2026-11-18-a1b2c3d`)** | Readable and sortable by age; names the exact commit; two builds the same day differ if the code differs. The convention other groups already use in the shared repository (group 2: `2026-11-10-7451494`) | Longer; a rebuild of the same commit the same day would reuse the tag, so the rule below forbids it |

## Decision

1. **Registry:** the course's Artifact Registry repository, images
   `dataeng/group8-ingestion` and `dataeng/group8-transform`.
2. **Tag:** `<build date YYYY-MM-DD>-<git short SHA>`, built from a clean
   working tree at that commit, for `linux/amd64` (what the scheduler and our
   Windows laptops run; Apple silicon runs it through emulation). Never
   `latest`. **A tag is pushed once and never pushed again**: before pushing,
   `gcloud artifacts docker tags list` must not show it.
3. **Which build runs:** the tag named in `README.md` ("Run the jobs from their
   images") and, from L07, in the DAG. Changing it is a pull request like any
   other.

### Rolling back

A rollback is pointing at the previous tag, never rebuilding:

```bash
REPO=europe-west1-docker.pkg.dev/data-engineering-i1/dataeng
gcloud artifacts docker tags list $REPO/group8-transform     # find the previous release
docker pull $REPO/group8-transform:<previous tag>            # same digest as when it was pushed
docker run --rm ... $REPO/group8-transform:<previous tag>    # the README's run command, with that tag
```

then a pull request that puts `<previous tag>` back in `README.md` (and, from
L07, in the DAG). The retention rule below guarantees the previous release
still exists.

## Retention policy

Per image (`group8-ingestion`, `group8-transform`):

| What | Kept for |
| --- | --- |
| The release in use (the tag in `README.md`, later in the DAG) | As long as it is in use |
| The release before it (the rollback target) | Until the next release replaces it |
| Any other release tag | Deleted when a new release is pushed, in the same pull request |
| Anything that is not a release (a test push, a probe) | Deleted the same day |
| An untagged version of our images (what a deleted tag leaves behind) | Deleted with it (`--delete-tags` on the digest) |

So at most two releases per image: at most 0.75 GiB of ours in the registry
(2 × (114 + 289) MB, less the base layers they share), about $0.03 a month
above the free 0.5 GiB if we were alone in it, which we are not: the free tier
is the whole course project's. Without the policy, one release a week is
another 0.38 GiB every week, never decided by anyone.

The repository is shared and its settings are not ours, so no cleanup policy
can do this for us: whoever pushes a release runs the deletion and pastes its
output in the pull request. The command:

```bash
gcloud artifacts docker images delete $REPO/<image>:<tag> --delete-tags --quiet
```

### Evidence: the policy run on 2026-11-18, and refused

We ran it, and it was refused. A test image that is not a release
(`group8-retention-probe`) was pushed, then deleted by the policy's command.
The output, as it came (only the error's troubleshooter URL and metadata cut):

```
$ date -u +%FT%TZ
2026-11-18T17:32:39Z

$ docker push $REPO/group8-retention-probe:2026-11-18-probe | grep -v -E "Preparing|Waiting|Pushing"
The push refers to repository [europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-retention-probe]
44136fa355b3: Already exists
e06463709fad: Pushed
0ac23a0345ff: Pushed
2026-11-18-probe: digest: sha256:81f8ad3b20b5d56e36c1a5be244ce89f37d327658427a0cb58b85f888d984ddc size: 855

$ gcloud artifacts docker images list $REPO --include-tags --filter="package~group8" --format="table(package.basename(),version.slice(7:19).join(\"\"),tags)"
Listing items under project data-engineering-i1, location europe-west1, repository dataeng.

IMAGE                   DIGEST        TAGS
group8-ingestion        815fbf668ce1
group8-ingestion        9959d5c35ebf
group8-ingestion        b893012dd397  2026-11-18-a6db6ab
group8-retention-probe  041d53c997ae
group8-retention-probe  81f8ad3b20b5  2026-11-18-probe
group8-retention-probe  ea272cd193d7
group8-transform        503bd79af4fc
group8-transform        83addaa479a4  2026-11-18-a6db6ab
group8-transform        b59285ae73b8

$ gcloud artifacts docker images delete $REPO/group8-retention-probe:2026-11-18-probe --delete-tags --quiet
Digests:
- europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-retention-probe@sha256:81f8ad3b20b5d56e36c1a5be244ce89f37d327658427a0cb58b85f888d984ddc

Tags:
- europe-west1-docker.pkg.dev/data-engineering-i1/dataeng/group8-retention-probe:2026-11-18-probe
ERROR: (gcloud.artifacts.docker.images.delete) PERMISSION_DENIED: Permission 'artifactregistry.tags.delete' denied on resource '//artifactregistry.googleapis.com/projects/data-engineering-i1/locations/europe-west1/repositories/dataeng/packages/group8-retention-probe/tags/2026-11-18-probe' (or it may not exist). [… troubleshooter URL and error metadata cut …]

$ gcloud artifacts docker images list $REPO --include-tags --filter="package~group8" --format="table(package.basename(),version.slice(7:19).join(\"\"),tags)"
Listing items under project data-engineering-i1, location europe-west1, repository dataeng.

IMAGE                   DIGEST        TAGS
group8-ingestion        815fbf668ce1
group8-ingestion        9959d5c35ebf
group8-ingestion        b893012dd397  2026-11-18-a6db6ab
group8-retention-probe  041d53c997ae
group8-retention-probe  81f8ad3b20b5  2026-11-18-probe
group8-retention-probe  ea272cd193d7
group8-transform        503bd79af4fc
group8-transform        83addaa479a4  2026-11-18-a6db6ab
group8-transform        b59285ae73b8
```

`PERMISSION_DENIED` on `artifactregistry.tags.delete`: our role on `dataeng`
can push and move tags, not delete. The registry's audit log shows we are not
alone. Every delete attempted on the repository in the last 30 days was a
group's test image, and every one was refused (status 7 is `PERMISSION_DENIED`):

```
$ gcloud logging read 'protoPayload.serviceName="artifactregistry.googleapis.com" AND protoPayload.methodName:("Delete")' --project=data-engineering-i1 --freshness=30d --limit=50 --format="value(timestamp.date('%Y-%m-%d %H:%M'),protoPayload.methodName,protoPayload.status.code,protoPayload.resourceName.basename(),protoPayload.authenticationInfo.principalEmail.split('@').slice(1).join(''))"
2026-11-18 17:32	google.devtools.artifactregistry.v1.ArtifactRegistry.DeleteTag	7	2026-11-18-probe	albertschool.com
2026-11-10 18:00	google.devtools.artifactregistry.v1.ArtifactRegistry.DeleteTag	7	2026-11-10-7451494	albertschool.com
2026-11-06 14:36	google.devtools.artifactregistry.v1.ArtifactRegistry.DeleteTag	7	20261106-probe	albertschool.com
2026-11-06 14:22	google.devtools.artifactregistry.v1.ArtifactRegistry.DeleteTag	7	20261106-probe	albertschool.com
2026-11-03 18:01	google.devtools.artifactregistry.v1.ArtifactRegistry.DeleteTag	7	20261103-step6-01	albertschool.com
```

The 2026-11-18 line is ours. The other tags match the probes of groups 6
(`20261103-step6-01`), 4 (`20261106-probe`) and 2 (`2026-11-10-7451494`), all
still in the repository on 2026-11-19.

So the policy is written and its command was run, but **it is not applied**:
`group8-retention-probe:2026-11-18-probe` (a few hundred bytes) is still in the
registry, and it will stay there until someone with a delete role on `dataeng`
runs the same command. Nothing else of ours breaks the policy today: we have
one release per image, the one in use.

## Consequences

- **Easier:** any build can be named, pulled back byte for byte (the digests in
  [`docs/reproduce.md`](../reproduce.md)) and rolled back to with three
  commands. No new account, no new resource, no public image.
- **Harder:** pulling needs a Google account with access to the project, so a
  newcomer outside the course cannot pull without being added. The two rules a
  repository setting would enforce (never re-push a tag; delete old releases)
  are kept by hand, and a forgotten deletion costs money nobody decided to
  spend. And today the deletion cannot be run at all by any of us: until the
  teaching team gives a group a delete role on `dataeng` (or deletes for us),
  the policy decides what should go and nobody can make it go.
- **To watch:** the size of our images in `dataeng`
  (`gcloud artifacts docker images list $REPO --include-tags`), and that the tag
  in `README.md` exists in the registry.
- **What would change our mind:**
  - *If someone outside the project had to pull* (an examiner without a role,
    another team), Docker Hub, accepting that the images and their layers are
    public.
  - *If we got our own repository* (L08 Terraform could create it), we would
    turn on immutable tags and a cleanup policy (keep the two most recent
    versions per image, delete untagged) and stop relying on discipline.
  - *If we released several times a day*, the date would stop helping and the
    SHA alone would do; if other teams depended on our images, a semantic
    version would tell them what changed.
