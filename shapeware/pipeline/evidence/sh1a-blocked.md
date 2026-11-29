# SH1a certification blocked

`sh1a-inconclusive-cert.json` records three reference runs. The same eight
assertions failed each time: P-01, P-02, P-04, P-12, P-13, P-15, P-26, P-27.

The existing contract requires a fixed 13-stage table and status, excludes the
trajectories side stage, expects an empty-home data refusal, and expects 15 DAG
tasks. The owner-requested selection changes require an effective stage table
and status, include trajectories, make tiny data work on an empty home, and add
a chain DAG target. These old assertions were left intact as required by the
shaping rules. A contract revision from the owner is needed before certification
or mutation evidence can pass for this surface.
