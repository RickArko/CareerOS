# Site deployment

`careeros career site` has three modes:

- `preview` — render and open `file://...` locally
- `deploy` — upload to S3 with a pre-signed URL (TTL-capped, private)
- `publish` — upload to a fixed prefix fronted by a public CloudFront alias

You can use CareerOS without ever deploying — `preview` works offline.

## What you need for `deploy`

- An S3 bucket (private; objects accessed via pre-signed URLs)
- AWS credentials configured for the `aws_profile` in `careeros.toml`
- IAM permissions: `s3:PutObject`, `s3:GetObject`

```toml
# careeros.toml
[site]
bucket      = "my-careeros-sites"
aws_profile = "careeros"
```

```bash
careeros career site deploy db/jobs/Acme/posting.md
# → https://my-careeros-sites.s3.amazonaws.com/j/<token>/index.html?...&X-Amz-Expires=604800
```

The token is random; the URL expires after `--expires` days (default 7).

## What you need for `publish`

`publish` is for the case where you want a durable, share-friendly URL —
e.g. you put `acme.careers.example.com` on your resume.

You need everything from `deploy`, **plus**:

- A wildcard CloudFront distribution (`*.careers.example.com`) pointing at
  the same bucket
- A wildcard ACM certificate
- A wildcard Route 53 alias

CareerOS does not create these — they are infrastructure decisions specific
to your account.  Once they exist, set `site.domain`:

```toml
[site]
bucket      = "my-careeros-sites"
domain      = "careers.example.com"
aws_profile = "careeros"
```

```bash
careeros career site publish db/jobs/Acme/posting.md
# → https://acme.careers.example.com
```

CareerOS uses the slugified company name as the subdomain by default
(override with `--prefix`).

## Recommended IAM policy

Minimal policy for the deploy-only path:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::my-careeros-sites/*"
    }
  ]
}
```

For `publish` you also need `s3:ListBucket` on the bucket itself if you
want `careeros career site list` to inspect remote state.

## Revoking a deployed site

```bash
careeros career site list
careeros career site revoke <token>     # for `deploy` URLs
careeros career site unpublish <prefix> # for `publish` paths
```
