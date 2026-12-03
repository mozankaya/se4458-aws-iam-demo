# infra/ – AWS infrastructure (Emir)

To be created with Terraform:

- [ ] Account security: MFA on root, billing alarm (e.g. 5 USD), admin IAM user for Emir
- [ ] 2 S3 buckets: `iamdemo-<suffix>-dev`, `iamdemo-<suffix>-reports` (`force_destroy = true`)
- [ ] 3 users, 3 groups, group policies (each group may assume only its own role)
- [ ] Virtual MFA device for `admin-user`
- [ ] 3 roles (`iamdemo-developer`, `iamdemo-analyst`, `iamdemo-admin`): trust policy + permission policy (MFA deny on Admin)
- [ ] Lambda role and Lambda deployment (zip from `lambda/`); `lambda:InvokeFunction` for the Developer role
- [ ] `ozan-dev` user: assume the three demo roles, `lambda:InvokeFunction`, `cloudtrail:LookupEvents`
- [ ] `terraform output` → `config.yaml`

Done manually (not with Terraform): access keys of the demo users.

Setup and teardown commands will be added here once the infrastructure is done. `terraform apply` / `destroy` are always run by a human.
