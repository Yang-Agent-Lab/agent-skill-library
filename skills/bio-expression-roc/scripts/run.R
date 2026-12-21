# 参数和依赖
args <- commandArgs(TRUE)
if (length(args) != 7) {
  stop('train.csv train_groups.csv validation.csv validation_groups.csv candidates.txt control case')
}
control <- args[6]
case <- args[7]
if (control == case || !nzchar(control) || !nzchar(case) ||
    trimws(control) != control || trimws(case) != case) {
  stop('groups must be distinct and have no surrounding whitespace')
}
suppressPackageStartupMessages(library(pROC))

# 读入并核对两套独立样本
x <- read.csv(args[1], check.names = FALSE, colClasses = "character")
y <- read.csv(args[3], check.names = FALSE, colClasses = "character")
g <- read.csv(args[2], check.names = FALSE, colClasses = "character")
h <- read.csv(args[4], check.names = FALSE, colClasses = "character")
genes <- readLines(args[5])
if (!length(genes) || any(!nzchar(genes)) ||
    any(trimws(genes) != genes) || anyDuplicated(genes)) {
  stop('invalid candidates')
}
for (i in 1:2) {
  m <- if (i == 1) x else y
  d <- if (i == 1) g else h
  if (ncol(m) < 2 || names(m)[1] != 'gene' ||
      !identical(names(d), c('sample', 'group'))) stop('invalid columns')
  if (anyNA(m$gene) || any(!nzchar(m$gene)) ||
      any(trimws(m$gene) != m$gene) || anyDuplicated(m$gene) ||
      any(!nzchar(names(m))) || any(trimws(names(m)) != names(m)) ||
      anyDuplicated(names(m)) || anyNA(d) || any(!nzchar(d$sample)) ||
      any(trimws(d$sample) != d$sample) || any(!nzchar(d$group)) ||
      any(trimws(d$group) != d$group) || anyDuplicated(d$sample)) {
    stop('invalid identifiers')
  }
  if (!setequal(names(m)[-1], d$sample) ||
      !setequal(unique(d$group), c(control, case)) ||
      any(table(d$group) < 2)) stop('invalid samples or groups')
  if (!all(genes %in% m$gene)) stop('candidate missing')
}
if (length(intersect(g$sample, h$sample)) > 0) {
  stop('training and validation sample IDs overlap')
}
g <- g[match(names(x)[-1], g$sample), ]
h <- h[match(names(y)[-1], h$sample), ]
if (dir.exists('results') || file.exists('results')) stop('results already exists')

# 按训练集中位数确定方向，两组数据均使用该方向
result <- data.frame()
for (gene in genes) {
  tr <- suppressWarnings(as.numeric(x[match(gene, x$gene), -1]))
  va <- suppressWarnings(as.numeric(y[match(gene, y$gene), -1]))
  if (any(!is.finite(c(tr, va)))) stop('invalid expression')
  difference <- median(tr[g$group == case]) - median(tr[g$group == control])
  if (difference == 0) stop('training median difference is zero; direction undefined')
  direction <- if (difference > 0) '<' else '>'
  for (i in 1:2) {
    v <- if (i == 1) tr else va
    d <- if (i == 1) g else h
    roc <- pROC::roc(d$group, v, levels = c(control, case), direction = direction, quiet = TRUE)
    ci <- pROC::ci.auc(roc, method = 'delong')
    p <- wilcox.test(v[d$group == case], v[d$group == control], exact = FALSE)$p.value
    row <- data.frame(
      gene = gene, dataset = c('train', 'validation')[i],
      case_minus_control = median(v[d$group == case]) -
        median(v[d$group == control]),
      locked_direction = direction, wilcoxon_p = p,
      auc = as.numeric(pROC::auc(roc)), ci_low = ci[1], ci_high = ci[3]
    )
    result <- rbind(result, row)
  }
}

# 保存结果
 dir.create('results')
write.csv(result, 'results/expression_roc.csv', row.names = FALSE)
