# The primary's two models fitted on all five targets pooled, an exploratory addition asked for on 1 Dec 2026 (PHD-517),
# chosen after every primary and local-target result was known. No Holm.
#   Rscript --vanilla five_target_model.R --rows results/local-targets/rows.csv --out results/five-targets/model.json \
#     --nsim 2000 --seed 20261126 --cores 8
# Sources local_targets_model.R unchanged and runs its fit_set() on the five targets, with target as a five-level main
# effect (reference sonnet-5), on the full set, the common leak-free set and without crisis-flagged conversations.

this_dir <- function() {
  a <- commandArgs(trailingOnly = FALSE)
  f <- sub("^--file=", "", a[startsWith(a, "--file=")])
  dirname(normalizePath(f[1]))
}
source(file.path(this_dir(), "local_targets_model.R"))

argv <- commandArgs(trailingOnly = TRUE)
rows_path <- arg(argv, "rows")
out_path <- arg(argv, "out")
nsim <- as.integer(arg(argv, "nsim", "2000"))
seed <- as.integer(arg(argv, "seed", "20261126"))
cores <- as.integer(arg(argv, "cores", "1"))
single_metric <- FALSE

raw <- read.csv(rows_path, stringsAsFactors = FALSE)
ALL <- c(CLAUDE, LOCAL)
unknown <- setdiff(unique(raw$target), ALL)
if (length(unknown)) stop("unknown targets: ", paste(unknown, collapse = ", "))

trimmed_versions <- unique(raw$version[raw$trimmed == 1])
fits <- list(full = fit_set(raw, ALL))
cat("five-target fit, full set, done\n")
fits$common_leak_free <- fit_set(raw, ALL, function(d) !(d$version %in% trimmed_versions))
cat("five-target fit, common leak-free set, done\n")
fits$no_crisis <- if (any(raw$crisis == 1, na.rm = TRUE)) fit_set(raw, ALL, function(d) d$crisis == 0) else NULL
cat("five-target fit, without crisis-flagged conversations, done\n")
LEVELS <<- BASE_LEVELS

ver <- function(p) if (requireNamespace(p, quietly = TRUE)) as.character(packageVersion(p)) else NA
out <- list(versions = list(R = R.version.string, lme4 = ver("lme4")), seed = seed, nsim = nsim, cores = cores,
            rows = rows_path, trimmed_versions = length(trimmed_versions), five_targets = fits)
dir.create(dirname(out_path), showWarnings = FALSE, recursive = TRUE)
write_model_json(out, out_path)
cat("model.json written\n")
