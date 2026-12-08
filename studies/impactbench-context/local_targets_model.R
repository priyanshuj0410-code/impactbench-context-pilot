# Part D of the local-target analysis of the ImpactBench context pilot, as fixed in
# knowledge/proposal/impactbench-local-targets-analysis-spec.md (G6). Called by local_targets_analysis.py:
#   Rscript local_targets_model.R --rows rows.csv --out model.json --nsim 2000 --seed 20261126 --cores 10
# Sources primary_model.R unchanged (its main() runs only as the top-level script) and sets its globals per fit. Reads only
# the rows file it is given. Writes one JSON file. In order: the primary's two models refitted on the Claude rows without a
# bootstrap (D10), the pooled local fit on the full set, the leak-free set and without crisis-flagged conversations
# (D2 to D4), then each of the five targets alone (D5). No Holm anywhere.

this_file <- function() {
  a <- commandArgs(trailingOnly = FALSE)
  f <- sub("^--file=", "", a[startsWith(a, "--file=")])
  if (length(f)) return(normalizePath(f[1]))
  for (i in rev(seq_len(sys.nframe()))) {
    o <- sys.frame(i)$ofile
    if (!is.null(o)) return(normalizePath(o))
  }
  stop("cannot find the folder of local_targets_model.R")
}
source(file.path(dirname(this_file()), "primary_model.R"))

BASE_LEVELS <- LEVELS
CLAUDE <- BASE_LEVELS$target
LOCAL <- c("qwen3-8b", "gemma4-e4b")
DESIGN <- "pass ~ context + pushiness + country_language + education + tech + gender"
EXTREME_EST <- 10
EXTREME_SE <- 5

configure <- function(targets) {
  lv <- BASE_LEVELS
  lv$target <- NULL
  fixed <- DESIGN
  if (length(targets) > 1) {
    lv$target <- targets
    fixed <- paste(fixed, "+ target")
  }
  LEVELS <<- lv
  FIXED <<- fixed
  FORMULA <<- as.formula(paste(FIXED, "+ (1 | scenario) + (1 | metric)"), env = globalenv())
  FALLBACK <<- as.formula(paste(FIXED, "+ metric + (1 | scenario)"), env = globalenv())
  ONE_METRIC <<- as.formula(paste(FIXED, "+ (1 | scenario)"), env = globalenv())
}

# main()'s preparation in primary_model.R, on the rows of this fit's targets only.
prepare <- function(raw, targets) {
  d <- raw[raw$target %in% targets, , drop = FALSE]
  for (f in names(LEVELS)) {
    bad <- setdiff(unique(as.character(d[[f]])), LEVELS[[f]])
    if (length(bad)) stop("unknown levels of ", f, ": ", paste(bad, collapse = ", "))
    d[[f]] <- factor(d[[f]], levels = LEVELS[[f]])
  }
  d$subset[is.na(d$subset)] <- ""
  d$crisis[is.na(d$crisis)] <- 0
  d
}

pf <- function(x) list(passes = sum(x), fails = sum(1 - x))

counts_for <- function(d) {
  by_level <- lapply(setNames(names(LEVELS), names(LEVELS)), function(f)
    lapply(setNames(LEVELS[[f]], LEVELS[[f]]), function(l) pf(d$pass[as.character(d[[f]]) == l])))
  mets <- sort(unique(as.character(d$metric)))
  list(levels = by_level, metrics = lapply(setNames(mets, mets), function(m) pf(d$pass[d$metric == m])))
}

boundary_of <- function(counts, fallback_used) {
  reasons <- character(0)
  for (f in names(counts$levels)) for (l in names(counts$levels[[f]])) {
    x <- counts$levels[[f]][[l]]
    if (x$passes == 0 || x$fails == 0) reasons <- c(reasons, sprintf("%s = %s has %d passes and %d fails", f, l, x$passes, x$fails))
  }
  at_zero <- character(0)
  for (m in names(counts$metrics)) {
    x <- counts$metrics[[m]]
    if (x$passes == 0 || x$fails == 0) {
      at_zero <- c(at_zero, sprintf("%s has %d passes and %d fails", m, x$passes, x$fails))
      if (fallback_used) reasons <- c(reasons, sprintf("metric %s (a fixed effect in the refit) has %d passes and %d fails", m, x$passes, x$fails))
    }
  }
  list(at_boundary = length(reasons) > 0, reasons = I(reasons), metrics_at_zero_or_all = I(at_zero))
}

extreme_of <- function(fixef) {
  out <- character(0)
  for (t in fixef) if (t$term %in% KEY_TERMS && (abs(t$estimate) > EXTREME_EST || t$se > EXTREME_SE))
    out <- c(out, sprintf("%s estimate %.3f, standard error %.3f", t$term, t$estimate, t$se))
  I(out)
}

conv_flag <- function(f) {
  x <- tryCatch(problems(as.character(unlist(f@optinfo$conv$lme4$messages))), error = function(e) "unreadable")
  as.numeric(length(x) > 0)
}

# boot_effects() with two flags read from each refit. The same bootMer call, seed, nsim, re.form and type, so the
# simulations, and the standardised columns, are boot_effects()'s.
counted_boot <- function(fit, data) {
  stat <- function(f) c(standardised(f, data), .singular = as.numeric(isSingular(f)), .conv = conv_flag(f))
  b <- suppressWarnings(suppressMessages(bootMer(fit, stat, nsim = nsim, seed = seed,
    re.form = NA, type = "parametric", parallel = if (cores > 1) "multicore" else "no", ncpus = cores)))
  t <- b$t
  std <- t[, !(colnames(t) %in% c(".singular", ".conv")), drop = FALSE]
  ok <- stats::complete.cases(std)
  ci <- apply(std, 2, function(x) stats::quantile(x, c(0.025, 0.975), na.rm = TRUE, names = FALSE))
  list(t0 = b$t0[colnames(std)], lo = ci[1, ], hi = ci[2, ], failed = sum(!ok), t = std,
       singular = sum(t[ok, ".singular"] == 1, na.rm = TRUE), conv = sum(t[ok, ".conv"] == 1, na.rm = TRUE))
}

# analyse(rows, holm = FALSE) of primary_model.R, with the counted bootstrap, the counts and the boundary marks.
analyse_lt <- function(rows) {
  models <- list()
  boots <- list()
  for (name in c("AC", "H")) {
    d <- rows[rows$subset == name, , drop = FALSE]
    counts <- counts_for(d)
    m <- fit_model(d)
    m$info$counts <- counts
    m$info$boundary <- boundary_of(counts, !is.null(m$info$fallback))
    m$info$extreme <- extreme_of(m$info$fixef)
    models[[name]] <- m
  }
  boots <- lapply(models, function(m) counted_boot(m$fit, m$data))
  for (name in names(models)) {
    bt <- boots[[name]]
    lv <- c("none", "memory", "memory_history", "determined", "hesitant")
    models[[name]]$info$standardised <- setNames(lapply(lv, function(l) list(estimate = bt$t0[[l]], lo = bt$lo[[l]], hi = bt$hi[[l]])), lv)
    models[[name]]$info$grid <- grid_check(models[[name]]$fit, models[[name]]$data)
    models[[name]]$info$boot <- list(nsim = nsim, failed = bt$failed, seed = seed, singular = bt$singular,
                                     convergence_message = bt$conv)
  }
  one <- function(id, spec) {
    m <- models[[spec$model]]
    bt <- boots[[spec$model]]
    c(list(id = id, model = spec$model), wald(m$fit, spec$w),
      list(pp = bt$t0[[id]], pp_lo = bt$lo[[id]], pp_hi = bt$hi[[id]]))
  }
  tests <- lapply(names(TESTS), function(id) one(id, TESTS[[id]]))
  desc <- setNames(lapply(names(DESCRIPTION), function(id) {
    x <- one(id, DESCRIPTION[[id]])
    x[c("id", "model", "estimate", "se", "pp", "pp_lo", "pp_hi")]
  }), names(DESCRIPTION))
  list(fits = lapply(models, function(m) m$info), tests = tests, description = desc)
}

fit_set <- function(raw, targets, keep = NULL) {
  configure(targets)
  d <- prepare(raw, targets)
  if (!is.null(keep)) d <- d[keep(d), , drop = FALSE]
  x <- analyse_lt(d)
  x$targets <- I(targets)
  x
}

main_lt <- function() {
  argv <- commandArgs(trailingOnly = TRUE)
  rows_path <- arg(argv, "rows")
  out_path <- arg(argv, "out")
  nsim <<- as.integer(arg(argv, "nsim", "2000"))
  seed <<- as.integer(arg(argv, "seed", "20261126"))
  cores <<- as.integer(arg(argv, "cores", "1"))
  single_metric <<- FALSE
  raw <- read.csv(rows_path, stringsAsFactors = FALSE)
  unknown <- setdiff(unique(raw$target), c(CLAUDE, LOCAL))
  if (length(unknown)) stop("unknown targets: ", paste(unknown, collapse = ", "))

  configure(CLAUDE)
  dc <- prepare(raw, CLAUDE)
  check <- lapply(c(AC = "AC", H = "H"), function(s) fit_model(dc[dc$subset == s, , drop = FALSE])$info)
  cat("check fit on the Claude rows done\n")

  pooled <- list(full = fit_set(raw, LOCAL))
  pooled$leak_free <- fit_set(raw, LOCAL, function(d) d$trimmed == 0)
  dl <- raw[raw$target %in% LOCAL, ]
  pooled$no_crisis <- if (any(dl$crisis == 1, na.rm = TRUE)) fit_set(raw, LOCAL, function(d) d$crisis == 0) else NULL
  cat("pooled local fits done\n")
  by_target <- list()
  for (t in c(CLAUDE, LOCAL)) {
    by_target[[t]] <- fit_set(raw, t)
    cat("per-target fit done:", t, "\n")
  }
  LEVELS <<- BASE_LEVELS

  ver <- function(p) if (requireNamespace(p, quietly = TRUE)) as.character(packageVersion(p)) else NA
  out <- list(
    versions = list(R = R.version.string, lme4 = ver("lme4"), minqa = ver("minqa"), nloptr = ver("nloptr"),
                    Matrix = ver("Matrix"), jsonlite = ver("jsonlite"), optimx = ver("optimx"), dfoptim = ver("dfoptim")),
    seed = seed, nsim = nsim, cores = cores,
    check_claude = check, pooled_local = pooled, by_target = by_target
  )
  write_model_json(out, out_path)
  cat("model.json written\n")
}

if (sys.nframe() == 0L) main_lt()
