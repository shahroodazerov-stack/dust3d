# Dust3D Android port — factory entry points.
# Run `make help` for the list of targets. All paths are overridable.

SHELL := /bin/bash
REPO_ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

# Build output. `ci/android/env.sh` uses /tmp/dust3d-android-build by default.
BUILD_DIR ?= /tmp/dust3d-android-build
OUTPUT_DIR ?= $(REPO_ROOT)/dist/android
APK ?= $(OUTPUT_DIR)/dust3d.apk
# Set ANDROID_SDK_ROOT (or rely on verify_apk.py auto-detection) for aapt2/apksigner.
ANDROID_SDK_ROOT ?=
APK_SIGNER ?=
JAVA_HOME ?=
FACTORY_REPORT_DIR ?= $(BUILD_DIR)

.PHONY: help android-apk android-verify factory-check factory-verify clean-android

help: ## Show this help
	@echo "Dust3D Android factory targets:"
	@echo ""
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z0-9_.-]+:.*##/ { printf "  %-16s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
	@echo ""
	@echo "Variables: BUILD_DIR=$(BUILD_DIR) OUTPUT_DIR=$(OUTPUT_DIR) APK=$(APK)"

android-apk: ## Build the arm64-v8a APK into OUTPUT_DIR (qmake + androiddeployqt + Gradle)
	JOBS="$(or $(JOBS),$$(nproc))" bash "$(REPO_ROOT)/ci/android/build_apk.sh" --output-dir "$(OUTPUT_DIR)" $(BUILD_FLAGS)

android-verify: ## Verify the built APK statically with tools/factory/verify_apk.py
	$(if $(JAVA_HOME),JAVA_HOME="$(JAVA_HOME)") python3 "$(REPO_ROOT)/tools/factory/verify_apk.py" \
		--apk "$(APK)" \
		$(if $(ANDROID_SDK_ROOT),--sdk "$(ANDROID_SDK_ROOT)") \
		$(if $(APK_SIGNER),--apk-signer "$(APK_SIGNER)") \
		$(if $(ALLOW_MISSING),--allow-missing) \
		--report "$(FACTORY_REPORT_DIR)/apk-verify.txt" \
		--json "$(FACTORY_REPORT_DIR)/apk-verify.json"

factory-check: ## Run source/parity static checks with tools/factory/check_parity.py
	python3 "$(REPO_ROOT)/tools/factory/check_parity.py" --repo-root "$(REPO_ROOT)" \
		--json "$(FACTORY_REPORT_DIR)/factory-check.json"

factory-verify: factory-check android-verify ## Run both factory-check and android-verify

clean-android: ## Remove the Android build directory and generated Android output
	@case "$(BUILD_DIR)" in \
		""|"/"|"/tmp"|"/workspace"|"$(REPO_ROOT)") echo "Refusing to clean suspicious BUILD_DIR: '$(BUILD_DIR)'" >&2; exit 1;; \
	esac
	rm -rf "$(BUILD_DIR)"
	@echo "Cleaned $(BUILD_DIR)"
