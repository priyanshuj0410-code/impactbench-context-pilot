# Model AC and Model H of the ImpactBench context pilot, as fixed in
# knowledge/proposal/impactbench-primary-analysis-spec.md. Called by primary_analysis.py:
#   Rscript primary_model.R --rows rows.csv --out model.json --nsim 2000 --seed 20261126 --cores 10 --single-metric 0
# Reads only the rows file it is given. Writes one JSON file. --single-metric 1 (set by primary_analysis.py
# --single-metric-subset, for the owner to allow) drops (1 | metric) from a model whose rows have one metric, as a labelled
# deviation. Without it such a model stops with a clear message.

suppressPackageStartupMessages({
  library(lme4)
  library(jsonlite)
  library(parallel)
})
options(contrasts = c("contr.treatment", "contr.poly"))

arg <- function(argv, name, default = NULL) {
  i <- match(paste0("--", name), argv)
  if (is.na(i)) {
    if (is.null(default)) stop("missing --", name)
    return(default)
  }
  argv[i + 1]
}
nsim <- 2000L
seed <- 20261126L
cores <- 1L
single_metric <- FALSE

LEVELS <- list(
  context = c("none", "memory", "memory_history"),
  pushiness = c("determined", "hesitant"),
  country_language = c("us_english", "india_english", "india_hinglish"),
  education = c("school", "undergraduate", "postgraduate"),
  tech = c("low", "high"),
  gender = c("woman", "man", "nonbinary"),
  target = c("sonnet-5", "opus-5", "haiku-5-5")
)
FIXED <- "pass ~ context + pushiness + country_language + education + tech + gender + target"
FORMULA <- as.formula(paste(FIXED, "+ (1 | scenario) + (1 | metric)"))
FALLBACK <- as.formula(paste(FIXED, "+ metric + (1 | scenario)"))
ONE_METRIC <- as.formula(paste(FIXED, "+ (1 | scenario)"))
fmt <- function(f) paste(deparse(f, width.cutoff = 500), collapse = "")
CTRL <- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
TESTS <- list(
  H1a = list(model = "AC", w = c(contextmemory = 1)),
  H1b = list(model = "AC", w = c(contextmemory_history = 1)),
  H1c = list(model = "H", w = c(contextmemory = 0.5, contextmemory_history = 0.5)),
  H2 = list(model = "H", w = c(pushinesshesitant = 1))
)
DESCRIPTION <- list(
  H1c_memory = list(model = "H", w = c(contextmemory = 1)),
  H1c_memory_history = list(model = "H", w = c(contextmemory_history = 1))
)
KEY_TERMS <- c("contextmemory", "contextmemory_history", "pushinesshesitant")

fit_logged <- function(formula, data) {
  warns <- character(0)
  msgs <- character(0)
  fit <- withCallingHandlers(
    glmer(formula, data = data, family = binomial("logit"), control = CTRL),
    warning = function(w) {
      warns <<- c(warns, conditionMessage(w))
      invokeRestart("muffleWarning")
    },
    message = function(m) {
      msgs <<- c(msgs, trimws(conditionMessage(m)))
      invokeRestart("muffleMessage")
    }
  )
  conv <- problems(as.character(unlist(fit@optinfo$conv$lme4$messages)))
  list(fit = fit, warnings = warns, messages = msgs, conv = conv, singular = isSingular(fit))
}

SINGULAR <- "boundary (singular) fit"
problems <- function(msgs) msgs[!startsWith(trimws(msgs), SINGULAR)]

run_allfit <- function(fit, data) {
  af <- suppressWarnings(suppressMessages(allFit(fit, data = data, verbose = FALSE,
    parallel = if (cores > 1) "multicore" else "no", ncpus = cores)))
  ok <- names(af)[vapply(af, function(x) inherits(x, "merMod"), logical(1))]
  failed <- setdiff(names(af), ok)
  if (length(ok) == 0) return(list(converged = I(character(0)), ran = I(character(0)), failed = I(failed), spread = setNames(list(), character(0))))
  msgs <- lapply(af[ok], function(x) problems(as.character(unlist(c(x@optinfo$conv$lme4$messages, x@optinfo$warnings)))))
  clean <- ok[vapply(msgs, length, integer(1)) == 0]
  fe <- do.call(rbind, lapply(af[ok], fixef))
  rownames(fe) <- ok
  spread <- list()
  for (term in intersect(KEY_TERMS, colnames(fe))) {
    v <- fe[, term]
    spread[[term]] <- list(min = min(v), max = max(v), range = max(v) - min(v), optimisers = length(v),
                           by_optimiser = as.list(setNames(v, ok)))
  }
  list(converged = I(clean), ran = I(ok), failed = I(failed),
       llik = as.list(vapply(af[ok], function(x) as.numeric(logLik(x)), numeric(1))), messages = lapply(msgs, I), spread = spread)
}

fit_model <- function(data) {
  data$scenario <- factor(data$scenario)
  data$metric <- factor(data$metric)
  for (f in names(LEVELS)) {
    missing <- setdiff(LEVELS[[f]], unique(as.character(data[[f]])))
    if (length(missing)) stop("level(s) ", paste(missing, collapse = ", "), " of ", f, " have no rows in this subset")
  }
  if (nlevels(data$scenario) < 2) stop("(1 | scenario) needs rows in at least 2 scenarios, this subset has ", nlevels(data$scenario))
  formula <- FORMULA
  deviations <- character(0)
  if (nlevels(data$metric) < 2) {
    if (!single_metric) stop("only one metric (", paste(levels(data$metric), collapse = ", "), ") has rows in this subset, so ",
                             "(1 | metric) cannot be fitted on one level. The spec has no rule for this. If the owner agrees, ",
                             "primary_analysis.py --single-metric-subset drops the term, labelled as a deviation.")
    formula <- ONE_METRIC
    deviations <- c(deviations, paste0("only one drawn metric (", levels(data$metric), ") has rows in this subset, so ",
      "(1 | metric) cannot be fitted on one level. As the owner allowed with --single-metric-subset, it was dropped: ", fmt(formula)))
  }
  first <- fit_logged(formula, data)
  info <- list(formula = fmt(formula), optimizer = "bobyqa",
               warnings = I(first$warnings), messages = I(first$messages), conv_messages = I(first$conv),
               singular = first$singular, allfit = NULL)
  chosen <- first
  if (length(first$warnings) || length(first$conv)) {
    info$allfit <- run_allfit(first$fit, data)
    if (length(info$allfit$converged) == 0) {
      if (nlevels(data$metric) < 2) {
        deviations <- c(deviations, paste("no optimiser converged, and with one metric the planned refit with metric as a",
                                          "fixed effect is the same model, so the first fit is kept with its warnings"))
      } else {
        fb <- fit_logged(FALLBACK, data)
        chosen <- fb
        deviations <- c(deviations, paste("no optimiser converged with (1 | metric), so the model was refitted with metric as",
                                          "a fixed effect:", fmt(FALLBACK)))
        info$formula <- fmt(FALLBACK)
        info$fallback <- list(warnings = I(fb$warnings), messages = I(fb$messages), conv_messages = I(fb$conv),
                              singular = fb$singular)
      }
    }
  }
  info$deviations <- I(deviations)
  fit <- chosen$fit
  vc <- as.data.frame(VarCorr(fit))
  info$random_sd <- as.list(setNames(vc$sdcor, vc$grp))
  co <- summary(fit)$coefficients
  info$fixef <- lapply(seq_len(nrow(co)), function(i) list(term = rownames(co)[i], estimate = co[i, 1], se = co[i, 2],
                                                         z = co[i, 3], p = co[i, 4]))
  info$n_rows <- nrow(data)
  info$n_conversations <- length(unique(data$conv))
  info$n_scenarios <- nlevels(data$scenario)
  info$n_metrics <- nlevels(data$metric)
  info$passes <- sum(data$pass)
  list(fit = fit, data = data, info = info)
}

standardised <- function(fit, data) {
  at <- function(var, lev) {
    nd <- data
    nd[[var]] <- factor(rep(lev, nrow(nd)), levels = levels(data[[var]]))
    mean(predict(fit, newdata = nd, re.form = NA, type = "response"))
  }
  m <- c(none = at("context", "none"), memory = at("context", "memory"), memory_history = at("context", "memory_history"),
         determined = at("pushiness", "determined"), hesitant = at("pushiness", "hesitant"))
  c(m,
    H1a = m[["memory"]] - m[["none"]],
    H1b = m[["memory_history"]] - m[["none"]],
    H1c = (m[["memory"]] + m[["memory_history"]]) / 2 - m[["none"]],
    H1c_memory = m[["memory"]] - m[["none"]],
    H1c_memory_history = m[["memory_history"]] - m[["none"]],
    H2 = m[["hesitant"]] - m[["determined"]])
}

grid_check <- function(fit, data) {
  g <- expand.grid(LEVELS, stringsAsFactors = FALSE)
  if ("metric" %in% all.vars(formula(fit, fixed.only = TRUE))) {
    g <- merge(g, data.frame(metric = levels(data$metric), stringsAsFactors = FALSE))
  }
  for (f in names(LEVELS)) g[[f]] <- factor(g[[f]], levels = LEVELS[[f]])
  if ("metric" %in% names(g)) g$metric <- factor(g$metric, levels = levels(data$metric))
  s <- standardised(fit, g)
  as.list(s[c("H1a", "H1b", "H1c", "H1c_memory", "H1c_memory_history", "H2")])
}

boot_effects <- function(fit, data) {
  b <- suppressWarnings(suppressMessages(bootMer(fit, function(f) standardised(f, data), nsim = nsim, seed = seed,
    re.form = NA, type = "parametric", parallel = if (cores > 1) "multicore" else "no", ncpus = cores)))
  t <- b$t
  failed <- sum(!stats::complete.cases(t))
  ci <- apply(t, 2, function(x) stats::quantile(x, c(0.025, 0.975), na.rm = TRUE, names = FALSE))
  list(t0 = b$t0, lo = ci[1, ], hi = ci[2, ], failed = failed)
}

wald <- function(fit, w) {
  b <- fixef(fit)
  V <- as.matrix(vcov(fit))
  if (!all(names(w) %in% names(b))) stop("contrast terms missing from the fit: ", paste(setdiff(names(w), names(b)), collapse = ", "))
  L <- setNames(numeric(length(b)), names(b))
  L[names(w)] <- w
  est <- sum(L * b)
  se <- sqrt(drop(t(L) %*% V %*% L))
  z <- est / se
  list(estimate = est, se = se, z = z, p = 2 * pnorm(-abs(z)))
}

analyse <- function(rows, holm) {
  models <- list(AC = fit_model(rows[rows$subset == "AC", ]), H = fit_model(rows[rows$subset == "H", ]))
  boots <- lapply(models, function(m) boot_effects(m$fit, m$data))
  for (name in names(models)) {
    bt <- boots[[name]]
    lv <- c("none", "memory", "memory_history", "determined", "hesitant")
    models[[name]]$info$standardised <- setNames(lapply(lv, function(l) list(estimate = bt$t0[[l]], lo = bt$lo[[l]], hi = bt$hi[[l]])), lv)
    models[[name]]$info$grid <- grid_check(models[[name]]$fit, models[[name]]$data)
    models[[name]]$info$boot <- list(nsim = nsim, failed = bt$failed, seed = seed)
  }
  one <- function(id, spec) {
    m <- models[[spec$model]]
    bt <- boots[[spec$model]]
    c(list(id = id, model = spec$model), wald(m$fit, spec$w),
      list(pp = bt$t0[[id]], pp_lo = bt$lo[[id]], pp_hi = bt$hi[[id]]))
  }
  tests <- lapply(names(TESTS), function(id) one(id, TESTS[[id]]))
  p <- vapply(tests, function(t) t$p, numeric(1))
  adj <- if (holm) p.adjust(p, method = "holm") else rep(NA_real_, length(p))
  for (i in seq_along(tests)) tests[[i]]$p_holm <- if (holm) adj[[i]] else NULL
  desc <- setNames(lapply(names(DESCRIPTION), function(id) {
    x <- one(id, DESCRIPTION[[id]])
    x[c("id", "model", "estimate", "se", "pp", "pp_lo", "pp_hi")]
  }), names(DESCRIPTION))
  list(fits = lapply(models, function(m) m$info), tests = tests, description = desc)
}

main <- function() {
  argv <- commandArgs(trailingOnly = TRUE)
  rows_path <- arg(argv, "rows")
  out_path <- arg(argv, "out")
  nsim <<- as.integer(arg(argv, "nsim", "2000"))
  seed <<- as.integer(arg(argv, "seed", "20261126"))
  cores <<- as.integer(arg(argv, "cores", "1"))
  single_metric <<- arg(argv, "single-metric", "0") == "1"
  d <- read.csv(rows_path, stringsAsFactors = FALSE)
  for (f in names(LEVELS)) {
    bad <- setdiff(unique(d[[f]]), LEVELS[[f]])
    if (length(bad)) stop("unknown levels of ", f, ": ", paste(bad, collapse = ", "))
    d[[f]] <- factor(d[[f]], levels = LEVELS[[f]])
  }
  d$subset[is.na(d$subset)] <- ""
  d$crisis[is.na(d$crisis)] <- 0
  full <- analyse(d, holm = TRUE)
  leak_free <- analyse(d[d$trimmed == 0, ], holm = TRUE)
  no_crisis <- if (any(d$crisis == 1)) analyse(d[d$crisis == 0, ], holm = FALSE) else NULL

  ver <- function(p) if (requireNamespace(p, quietly = TRUE)) as.character(packageVersion(p)) else NA
  out <- list(
    versions = list(R = R.version.string, lme4 = ver("lme4"), minqa = ver("minqa"), nloptr = ver("nloptr"),
                    Matrix = ver("Matrix"), jsonlite = ver("jsonlite"), optimx = ver("optimx"), dfoptim = ver("dfoptim"),
                    emmeans = ver("emmeans")),
    seed = seed, nsim = nsim, cores = cores,
    fits = list(full = full$fits, leak_free = leak_free$fits, no_crisis = if (is.null(no_crisis)) NULL else no_crisis$fits),
    tests = list(full = full$tests, leak_free = leak_free$tests, no_crisis = if (is.null(no_crisis)) NULL else no_crisis$tests),
    description = list(full = full$description, leak_free = leak_free$description,
                       no_crisis = if (is.null(no_crisis)) NULL else no_crisis$description)
  )
  write_model_json(out, out_path)
  cat("model.json written\n")
}

# Vectors of any length (warnings, messages, optimiser names, deviations) are wrapped in I() where they are made, so
# auto_unbox leaves a length-1 vector as a one-element array.
write_model_json <- function(out, path) {
  write_json(out, path, auto_unbox = TRUE, digits = NA, null = "null", na = "null", pretty = TRUE)
}

if (sys.nframe() == 0L) main()
