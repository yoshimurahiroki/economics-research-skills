find_project_root <- function(path = getwd()) {
  path <- normalizePath(path, mustWork = TRUE)
  repeat {
    if (file.exists(file.path(path, "rproject.toml"))) {
      return(path)
    }
    parent <- dirname(path)
    if (identical(parent, path)) {
      stop("Project marker rproject.toml is missing.", call. = FALSE)
    }
    path <- parent
  }
}

project_root <- find_project_root()
rv_library_at <- function(root) {
  if (!nzchar(Sys.which("rv")) || !dir.exists(root)) {
    return(character(0))
  }
  path <- tryCatch(local({
    previous_directory <- setwd(root)
    on.exit(setwd(previous_directory))
    system2("rv", "library", stdout = TRUE)
  }), error = function(e) character(0), warning = function(w) character(0))
  if (length(path) != 1L) {
    return(character(0))
  }
  if (!grepl("^/", path)) {
    path <- file.path(root, path)
  }
  path
}

rv_library <- rv_library_at(project_root)
if (length(rv_library) == 1L && dir.exists(rv_library)) {
  .libPaths(unique(c(rv_library, .libPaths())))
}
