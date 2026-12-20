# Usage

Lower large, fridge-cold eggs into boiling water and start **Soft (6 min)**, **Medium (8 min)** or **Hard (11 min)** with `egg-exactly soft`, `egg-exactly medium` or `egg-exactly hard`. Keep a gentle boil.

In the terminal, **p** pauses/resumes, **r** resets and restarts, **Space/Enter** acknowledges the bell, and **q** quits. When cooking finishes, move the eggs to ice water and press **c** to start the separate **2 min ice bath**. It never starts automatically.

For scripts, `egg-exactly start soft --detach` saves a deadline and exits; it does not launch a background alarm daemon. Inspect it with `egg-exactly status --json`, acknowledge with `egg-exactly stop` and start the ice bath with `egg-exactly cool`. Terminal bell and desktop notification behavior depend on the platform.
