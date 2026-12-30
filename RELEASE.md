# GitHub Pages release and recovery

[Public portfolio](https://jbandrew590.github.io/) · [Source](https://github.com/JBAndrew590/JBAndrew590.github.io) · [Deployment history](https://github.com/JBAndrew590/JBAndrew590.github.io/actions)

## Review a change

Clone the repository, create a feature branch and run the checks in the [README](README.md). Review the staged diff, author identity and generated pages. Keep data, credentials and personal documents out of commits. Open a pull request against main. Preserve the existing Pages source and DNS settings.

```sh
git clone https://github.com/JBAndrew590/JBAndrew590.github.io.git
cd JBAndrew590.github.io
git switch -c portfolio-update
```

## Publishing

Pull requests receive read-only verification. The deploy job follows verified main builds, has only Pages and identity-token write permissions, and publishes the docs artifact. The million-payment comparison is a separate manual workflow. Require the verify check through repository rules where available.

## Verify and recover

Check the Actions run for the exact remote SHA and wait for deployment success. Verify its environment URL and current Pages settings. Open the site with a fresh cache and inspect the title, dark styles, diagram, replay, refund, repair and résumé download. With Chromium and the development dependencies installed, run the hosted checks against that URL.

```sh
python tests/browser.py https://jbandrew590.github.io/
```

If the build fails, inspect the first failed job. For stale generated pages run the Python build and review the diff. For a 404 verify the Pages source, environment, artifact root index.html and selected branch. For a stale site compare the served report and asset responses with the intended commit. An accepted push or queued build alone is insufficient.

To roll back a published regression, revert the release on a new review branch, rerun all checks and merge normally. Verify the replacement SHA and public demo. If the very first release is broken and there is no prior good deployment, unpublish Pages until repaired. Preserve the repository and DNS settings.

[GitHub publishing sources](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) · [Custom Pages workflows](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) · checked 29 December 2026.
