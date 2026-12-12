# MuJoCo Warp 3.8.1: preserve constraint force for converged worlds

This is an opt-in compatibility backport for the pinned MuJoCo Warp 3.8.1 package. It fixes the particular sparse-solver bug reported in [upstream #1500](https://github.com/google-deepmind/mujoco_warp/issues/1500) and addressed by [upstream #1501](https://github.com/google-deepmind/mujoco_warp/pull/1501). It is not a walking-policy fix.

The sparse constraint-force buffer was cleared for every world on each solver iteration, but only unconverged worlds were recomputed. If one world converged earlier than the others, its final constraint forces were lost. The backport clears only unconverged rows, leaving their existing recomputation unchanged.

## Try it in a disposable environment

From the repository root, copy the installed, unmodified **3.8.1** package to a temporary overlay, then apply the patch there:

```sh
overlay="$(mktemp -d)"
pkg="$(python -c 'import mujoco_warp; print(mujoco_warp.__path__[0])')"
cp -R "$pkg" "$overlay/mujoco_warp"
patch -d "$overlay" -p1 < software/training/patches/mujoco-warp-3.8.1-preserve-constraint-force.patch
export PYTHONPATH="$overlay${PYTHONPATH:+:$PYTHONPATH}"
```

Run the simulation in that shell. To remove the overlay from subsequent runs, use a new shell. Do not apply to a newer release or to a shared installed package. No production dependency or lockfile is changed.

## Verification and boundaries

- Mac CPU, pinned mjlab 1.3.0 and Warp 1.12.0. On a matched single-vs-three-world case, the unpatched batch incorrectly returned zero for a target with a 0.033023018 Nm peak. The backport returned the same nonzero value as the matched single world, with identical constraint forces and acceleration for the tested step.
- The registered HD1910 navigation task ran 4 CPU environments for 16 control steps, passed termination checks and a small PPO/export smoke test, and left the frozen 8498 weights unchanged.
- Not verified on CUDA or real hardware. Some initial conditions still fail to start walking identically in single and batch runs. This backport does not claim to solve that problem.
