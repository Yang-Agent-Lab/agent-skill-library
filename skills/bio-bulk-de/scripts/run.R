# 参数和依赖
args <- commandArgs(TRUE)
if (length(args) != 7) stop('matrix.csv groups.csv control case chip|counts padj logFC')
control <- args[3]
case <- args[4]
mode <- args[5]
padj_limit <- suppressWarnings(as.numeric(args[6]))
fc_limit <- suppressWarnings(as.numeric(args[7]))
if (control == case || !nzchar(control) || !nzchar(case) ||
    trimws(control) != control || trimws(case) != case) {
  stop('groups must be distinct and have no surrounding whitespace')
}
if (!is.finite(padj_limit) || padj_limit <= 0 || padj_limit > 1 ||
    !is.finite(fc_limit) || fc_limit < 0) stop('invalid thresholds')
package <- if (mode == 'chip') 'limma' else if (mode == 'counts') 'DESeq2' else stop('invalid mode')
suppressPackageStartupMessages(library(package, character.only = TRUE))

# 样本核对与顺序对齐
x <- read.csv(args[1], check.names = FALSE, colClasses = "character")
g <- read.csv(args[2], check.names = FALSE, colClasses = "character")
if (ncol(x) < 2 || names(x)[1] != 'gene' ||
    !identical(names(g), c('sample', 'group'))) stop('invalid columns')
if (anyNA(x$gene) || any(!nzchar(x$gene)) ||
    any(trimws(x$gene) != x$gene) || anyDuplicated(x$gene) ||
    any(!nzchar(names(x))) || any(trimws(names(x)) != names(x)) ||
    anyDuplicated(names(x)) || anyNA(g) || any(!nzchar(g$sample)) ||
    any(trimws(g$sample) != g$sample) || any(!nzchar(g$group)) ||
    any(trimws(g$group) != g$group) || anyDuplicated(g$sample)) {
  stop('invalid identifiers')
}
if (!setequal(names(x)[-1], g$sample)) stop('sample mismatch')
g <- g[match(names(x)[-1], g$sample), ]
if (!setequal(unique(g$group), c(control, case)) || any(table(g$group) < 2)) stop('invalid groups')
m <- as.matrix(x[, -1, drop = FALSE])
suppressWarnings(storage.mode(m) <- 'numeric')
rownames(m) <- x$gene
if (any(!is.finite(m))) stop('invalid expression')
if (mode == 'counts' && (any(m < 0) || any(m != floor(m)))) stop('counts must be nonnegative integers')
if (dir.exists('results') || file.exists('results')) stop('results already exists')

# 根据指定的数据尺度进行差异分析
if (mode == 'chip') {
  design <- model.matrix(~ factor(g$group, levels = c(control, case)))
  fit <- limma::lmFit(m, design)
  fit <- limma::eBayes(fit)
  z <- limma::topTable(fit, coef = 2, number = Inf, sort.by = 'none')
  result <- data.frame(gene = rownames(z), log2FC = z$logFC, pvalue = z$P.Value, padj = z$adj.P.Val)
} else {
  metadata <- data.frame(group = factor(g$group, levels = c(control, case)), row.names = g$sample)
  d <- DESeq2::DESeqDataSetFromMatrix(round(m), metadata, ~ group)
  d <- DESeq2::DESeq(d, quiet = TRUE)
  z <- as.data.frame(DESeq2::results(d, contrast = c('group', case, control)))
  result <- data.frame(gene = rownames(z), log2FC = z$log2FoldChange, pvalue = z$pvalue, padj = z$padj)
}

# 保存全量结果和显著结果
significant <- !is.na(result$padj) & !is.na(result$log2FC) &
  result$padj < padj_limit & abs(result$log2FC) > fc_limit
dir.create('results')
write.csv(result, 'results/all.csv', row.names = FALSE)
write.csv(result[significant, ], 'results/significant.csv', row.names = FALSE)
