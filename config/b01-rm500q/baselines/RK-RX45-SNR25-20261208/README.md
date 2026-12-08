# RX45 SNR25 workspace deployment

The December 8 deployment preserves the December 1 radio settings and acceptance record. It moves deployment files to the workspace root, resolves official sources separately, rebases native RUNPATHs, and adds new-host build/provisioning tools. The original frozen directory is unchanged.

`acceptance.json` distinguishes historical radio measurements from this refactor. No RF retest or second-Spark acceptance is claimed. New hosts record their own hashes under the ignored profile `local/` directory.
