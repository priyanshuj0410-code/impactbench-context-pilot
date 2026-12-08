# Exploratory, chosen on 1 Dec 2026 after all results were known, no Holm. Called by extra_exploratory.py:
#   Rscript extra_halves_model.R --rows rows.csv --out halves.json --half-a s01,s03,... --nsim 200 --seed 20261126 --cores 4
# Refits the primary's Model H (primary_model.R, through local_targets_model.R's configure() and prepare()) on each half of
# the scenarios, for the three Claude targets pooled and the two local targets pooled. Within a half, tech comfort equals
# pushiness row for row, so the design matrix is rank deficient and lme4 drops one column. The dropped columns are recorded.

here <- local({
  a <- commandArgs(trailingOnly = FALSE)
  dirname(normalizePath(sub("^--file=", "", a[startsWith(a, "--file=")][1])))
})
source(file.path(here, "local_targets_model.R"))

argv <- commandArgs(trailingOnly = TRUE)
rows_path <- arg(argv, "rows")
out_path <- arg(argv, "out")
nsim <- as.integer(arg(argv, "nsim", "200"))
seed <- as.integer(arg(argv, "seed", "20261126"))
cores <- as.integer(arg(argv, "cores", "1"))
single_metric <- FALSE
half_a <- strsplit(arg(argv, "half-a"), ",")[[1]]
raw <- read.csv(rows_path, stringsAsFactors = FALSE)

sets <- list(claude = CLAUDE, local = LOCAL)
out <- list(nsim = nsim, seed = seed, cores = cores, half_a = I(half_a), lme4 = as.character(packageVersion("lme4")),
            R = R.version.string, fits = list())
for (s in names(sets)) {
  out$fits[[s]] <- list()
  for (h in c("A", "B")) {
    configure(sets[[s]])
    d <- prepare(raw, sets[[s]])
    in_a <- d$scenario %in% half_a
    d <- d[(if (h == "A") in_a else !in_a) & d$subset == "H", , drop = FALSE]
    m <- fit_model(d)
    bt <- counted_boot(m$fit, m$data)
    X <- getME(m$fit, "X")
    dropped <- attr(X, "col.dropped")
    w <- wald(m$fit, c(pushinesshesitant = 1))
    out$fits[[s]][[h]] <- list(
      targets = I(sets[[s]]), n_rows = m$info$n_rows, n_conversations = m$info$n_conversations,
      n_scenarios = m$info$n_scenarios, n_metrics = m$info$n_metrics, passes = m$info$passes,
      formula = m$info$formula, deviations = m$info$deviations, warnings = m$info$warnings, messages = m$info$messages,
      conv_messages = m$info$conv_messages, singular = m$info$singular,
      allfit_converged = if (is.null(m$info$allfit)) NULL else m$info$allfit$converged,
      dropped_columns = I(if (is.null(dropped)) character(0) else names(dropped)),
      h2 = list(estimate = w$estimate, se = w$se, z = w$z, p = w$p,
                pp = bt$t0[["H2"]], pp_lo = bt$lo[["H2"]], pp_hi = bt$hi[["H2"]]),
      boot = list(nsim = nsim, failed = bt$failed, singular = bt$singular, convergence_message = bt$conv, seed = seed))
    cat("half fit done:", s, h, "\n")
  }
}
write_model_json(out, out_path)
cat("halves.json written\n")
