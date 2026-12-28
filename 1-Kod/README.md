# EXT4 Explorer – Inode, Extent & Journal Analyzer

BMU1301 Operating Systems term project (Bitlis Eren University). A local web application and a set of
reproducible experiments that inspect the internals of the ext4 file system (inodes, extents, jbd2 journal)
on a loopback disk image, using real Linux tools (`dumpe2fs`, `debugfs`, `tune2fs`, `filefrag`, `stat`, `e2fsck`).

```bash
sudo bash scripts/hepsini_calistir.sh   # run experiments 0-5 (5 repetitions) -> results/, evidence/
sudo python3 app/app.py                  # open http://localhost:8080
python3 -m unittest discover -s tests    # unit tests (no root needed)
```

Only the Python 3 standard library is used. Full documentation (Turkish): **BENIOKU.md**.
