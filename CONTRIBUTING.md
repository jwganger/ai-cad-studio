# Owner-authorized development

This repository showcases proprietary shop software. Only undertake changes with the owner's permission. Use a private branch based on a recorded commit. Keep commercial projects, capture data, customer records and operational configuration outside the checkout. Use a new disposable database for each experiment.

1. Reproduce the problem using an invented part. Record units, datums, affected region, intended change, preserved features and approval state.
2. Add a failing regression and change the owning module. Keep earlier phases until their callers have migrated. Preserve original evidence and avoid moving part origins to simplify a test.
3. Follow the [verification guide](docs/ENGINEERING.md). Run checks from the root. Review generated JS alongside TypeScript. Keep runtime upgrades and product decisions in separate commits.
4. Record results, omitted fixtures, assumptions and rollback in the review. Use synthetic screenshots only. Do not enable a provider, upload captures, connect a printer or release a design during CI.
5. Request separate approval for publication and for production deployment. A branch passing CI grants neither.

For a private security finding see [SECURITY.md](SECURITY.md).
