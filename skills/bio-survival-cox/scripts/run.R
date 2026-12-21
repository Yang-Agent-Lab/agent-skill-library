args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 3) stop('需要输入文件、输出目录和至少一个协变量')
if (!requireNamespace('survival', quietly = TRUE)) stop('缺少 survival 包')
input <- args[1]
out <- args[2]
variables <- args[-c(1, 2)]
if (dir.exists(out) || file.exists(out)) stop('输出路径已经存在')
if (anyDuplicated(variables) || any(variables %in% c('id', 'time', 'event'))) stop('协变量不合法')
# 检查输入与统计单位。
data <- read.csv(input, check.names = FALSE, stringsAsFactors = FALSE,
                 colClasses = c(id = "character"))
if (anyDuplicated(names(data))) stop('重复列名')
if (!all(c('id', 'time', 'event', variables) %in% names(data))) stop('缺少列')
if (anyNA(data[, c('id', 'time', 'event', variables), drop = FALSE])) stop('存在缺失值')
if (any(!nzchar(data$id) | data$id != trimws(data$id) |
        toupper(data$id) %in% c("NA", "NAN", "NULL", "N/A")) || anyDuplicated(data$id)) stop('受试者 ID 无效或重复')
if (!is.numeric(data$time) || any(!is.finite(data$time)) || any(data$time <= 0)) stop('时间无效')
if (!is.numeric(data$event) || any(!data$event %in% c(0, 1)) || sum(data$event) == 0) stop('事件无效')
for (name in variables) {
  if (!is.numeric(data[[name]]) || any(!is.finite(data[[name]]))) stop('协变量须为有限数值')
}
# 构建设计矩阵并拟合。
x <- as.matrix(data[, variables, drop = FALSE])
if (qr(cbind(1, x))$rank != ncol(x) + 1) stop('设计矩阵秩亏')
colnames(x) <- paste0('x', seq_along(variables))
fit_data <- data.frame(time = data$time, event = data$event, x, check.names = FALSE)
formula <- reformulate(colnames(x), response = 'survival::Surv(time, event)')
options(warn = 2)
fit <- survival::coxph(formula, data = fit_data, x = TRUE)
if (any(!is.finite(coef(fit))) || any(!is.finite(vcov(fit)))) stop('模型拟合无效')
s <- summary(fit)
result <- data.frame(variable = variables, HR = s$conf.int[, 'exp(coef)'], lower95 = s$conf.int[, 'lower .95'], upper95 = s$conf.int[, 'upper .95'], p = s$coefficients[, 'Pr(>|z|)'], row.names = NULL)
if (any(!is.finite(as.matrix(result[, -1, drop = FALSE])))) stop('估计值无效')
ph <- survival::cox.zph(fit)
if (any(!is.finite(ph$table))) {
  message("警告：比例风险检验含非有限值，不能据此判断相应检验。")
}
ph_table <- data.frame(variable = rownames(ph$table), ph$table, row.names = NULL, check.names = FALSE)
ph_table$variable[seq_along(variables)] <- variables
# 全部计算成功后才创建输出目录。
if (!dir.create(out)) stop('无法创建输出目录')
write.csv(result, file.path(out, 'coefficients.csv'), row.names = FALSE)
write.csv(ph_table, file.path(out, 'ph_test.csv'), row.names = FALSE)
write.csv(data.frame(n = nrow(data), events = sum(data$event), variables = paste(variables, collapse = ';')), file.path(out, 'summary.csv'), row.names = FALSE)
