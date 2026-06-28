<template>
  <div class="quality-page">
    <el-card class="page-card">
      <div slot="header" class="card-header">
        <div>
          <div class="title">数据质量评估</div>
          <div class="subtitle">
            系统会根据数据类型自动选择质控方式：原始波形检查、SEED 特征完整性检查或模型输入有效性检查。
          </div>
        </div>
        <el-button icon="el-icon-refresh" @click="loadDatasets">刷新数据</el-button>
      </div>

      <el-row :gutter="18">
        <el-col :span="10">
          <el-card shadow="never" class="inner-card">
            <div slot="header">选择 EEG 数据</div>

            <el-select
              v-model="selectedDatasetId"
              placeholder="请选择要评估的数据"
              filterable
              style="width: 100%;"
              @change="handleDatasetChange"
            >
              <el-option
                v-for="item in datasets"
                :key="item.id"
                :label="formatDatasetLabel(item)"
                :value="item.id"
              >
                <div class="option-row">
                  <span>{{ item.filename }}</span>
                  <el-tag size="mini" :type="datasetTagType(item.dataset_type)">
                    {{ item.display_type || displayTypeText(item.dataset_type) }}
                  </el-tag>
                </div>
              </el-option>
            </el-select>

            <div v-if="selectedDataset" class="dataset-info">
              <el-descriptions :column="1" size="mini" border>
                <el-descriptions-item label="文件名">
                  {{ selectedDataset.filename }}
                </el-descriptions-item>
                <el-descriptions-item label="系统识别类型">
                  <el-tag :type="datasetTagType(selectedDataset.dataset_type)">
                    {{ selectedDataset.display_type || displayTypeText(selectedDataset.dataset_type) }}
                  </el-tag>
                </el-descriptions-item>
                <el-descriptions-item label="可波形预览">
                  {{ selectedDataset.can_preview_wave ? '是' : '否' }}
                </el-descriptions-item>
                <el-descriptions-item label="可验证指标">
                  {{ selectedDataset.can_validate ? '是，可计算 ACC / Macro-F1' : '否，无真实标签时不计算' }}
                </el-descriptions-item>
                <el-descriptions-item label="当前状态">
                  {{ selectedDataset.status || '-' }}
                </el-descriptions-item>
              </el-descriptions>

              <el-alert
                class="detect-alert"
                type="info"
                :closable="false"
                :title="selectedDataset.detect_message || typeHelpText(selectedDataset.dataset_type)"
              />
            </div>

            <div class="action-row">
              <el-button
                type="primary"
                icon="el-icon-data-analysis"
                :loading="evaluating"
                :disabled="!selectedDatasetId"
                @click="evaluateQuality"
              >
                开始质量评估
              </el-button>
              <el-button
                icon="el-icon-document"
                :disabled="!selectedDatasetId"
                @click="loadLatestReport"
              >
                最近报告
              </el-button>
            </div>
          </el-card>
        </el-col>

        <el-col :span="14">
          <el-card shadow="never" class="inner-card result-card">
            <div slot="header" class="result-header">
              <span>评估结果</span>
              <el-tag v-if="report" :type="scoreTagType(report.score)">
                {{ report.level_text || levelText(report.level) }}
              </el-tag>
            </div>

            <el-empty v-if="!report" description="请选择数据并点击开始质量评估" />

            <div v-else>
              <div class="score-panel">
                <div class="score-number">{{ formatScore(report.score) }}</div>
                <div class="score-meta">
                  <div class="score-title">{{ report.display_type || qualityTypeText(report.quality_type) }}</div>
                  <div class="score-summary">{{ report.summary }}</div>
                </div>
              </div>

              <el-row :gutter="12" class="metric-row">
                <el-col :span="8">
                  <div class="metric-box">
                    <span>数据类型</span>
                    <b>{{ displayTypeText(report.dataset_type) }}</b>
                  </div>
                </el-col>
                <el-col :span="8">
                  <div class="metric-box">
                    <span>评分等级</span>
                    <b>{{ report.level_text || levelText(report.level) }}</b>
                  </div>
                </el-col>
                <el-col :span="8">
                  <div class="metric-box">
                    <span>评估类别</span>
                    <b>{{ qualityTypeText(report.quality_type) }}</b>
                  </div>
                </el-col>
              </el-row>

              <el-divider content-position="left">检查项</el-divider>

              <el-table :data="report.checks || []" border size="small" class="checks-table">
                <el-table-column label="检查项" prop="name" min-width="150" />
                <el-table-column label="结果" width="90">
                  <template slot-scope="scope">
                    <el-tag size="mini" :type="scope.row.passed ? 'success' : severityTag(scope.row.severity)">
                      {{ scope.row.passed ? '通过' : '异常' }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="说明" prop="message" min-width="260" />
                <el-table-column label="附加值" min-width="180">
                  <template slot-scope="scope">
                    <span class="small-json">{{ valueText(scope.row.value) }}</span>
                  </template>
                </el-table-column>
              </el-table>

              <el-divider content-position="left">处理建议</el-divider>

              <el-alert
                v-for="(item, index) in report.suggestions || []"
                :key="index"
                class="suggestion-item"
                type="warning"
                :closable="false"
                :title="item"
              />

              <el-collapse class="detail-collapse">
                <el-collapse-item title="查看完整质控 JSON" name="json">
                  <pre class="json-box">{{ prettyJson(report) }}</pre>
                </el-collapse-item>
              </el-collapse>
            </div>
          </el-card>
        </el-col>
      </el-row>
    </el-card>
  </div>
</template>

<script>
import axios from 'axios'

export default {
  name: 'EegQuality',
  data() {
    return {
      datasets: [],
      selectedDatasetId: null,
      report: null,
      evaluating: false,
      loadingDatasets: false
    }
  },
  computed: {
    selectedDataset() {
      return this.datasets.find(item => item.id === this.selectedDatasetId) || null
    }
  },
  created() {
    this.loadDatasets()
  },
  methods: {
    notifySuccess(message) {
      if (this.$msg) return this.$msg.success(message)
      if (this.$message) return this.$message.success(message)
    },
    notifyError(message) {
      if (this.$msg) return this.$msg.error(message)
      if (this.$message) return this.$message.error(message)
      console.error(message)
    },
    async loadDatasets() {
      this.loadingDatasets = true
      try {
        const res = await axios.get('/eeg/list')
        const payload = res.data || {}
        this.datasets = payload.data || payload.result || []

        if (!this.selectedDatasetId && this.datasets.length > 0) {
          this.selectedDatasetId = this.datasets[0].id
        }
      } catch (error) {
        console.error('[loadDatasets error]', error)
        this.notifyError('加载 EEG 数据列表失败')
      } finally {
        this.loadingDatasets = false
      }
    },
    handleDatasetChange() {
      this.report = null
    },
    async evaluateQuality() {
      if (!this.selectedDatasetId) {
        this.notifyError('请先选择 EEG 数据')
        return
      }

      this.evaluating = true
      try {
        const res = await axios.post(`/quality/evaluate/${this.selectedDatasetId}`)
        const payload = res.data || {}
        this.report = payload.data || payload.result || payload
        this.notifySuccess('质量评估完成')
        await this.loadDatasets()
      } catch (error) {
        console.error('[evaluateQuality error]', error)
        const message = error.response && error.response.data
          ? (error.response.data.message || error.response.data.msg || '质量评估失败')
          : '质量评估失败'
        this.notifyError(message)
      } finally {
        this.evaluating = false
      }
    },
    async loadLatestReport() {
      if (!this.selectedDatasetId) {
        this.notifyError('请先选择 EEG 数据')
        return
      }

      try {
        const res = await axios.get(`/quality/latest/${this.selectedDatasetId}`)
        const payload = res.data || {}
        const data = payload.data || payload.result || null
        if (!data) {
          this.report = null
          this.notifyError('暂无质量评估记录')
          return
        }
        this.report = data
      } catch (error) {
        console.error('[loadLatestReport error]', error)
        this.notifyError('加载最近质量报告失败')
      }
    },
    formatDatasetLabel(item) {
      const type = item.display_type || this.displayTypeText(item.dataset_type)
      return `${item.filename}（${type}）`
    },
    displayTypeText(type) {
      const map = {
        raw_wave: '原始波形',
        seed_extracted_features: '科研验证数据',
        seed_de_feature: '模型验证数据',
        unknown: '未知格式'
      }
      return map[type] || type || '未知格式'
    },
    typeHelpText(type) {
      const map = {
        raw_wave: '原始 EEG 波形：评估信号质量，例如缺失值、平直通道、异常幅值和频带能量。',
        seed_extracted_features: 'SEED 特征文件：评估 de_LDS trial 完整性、特征形状、NaN/Inf 和样本数量。',
        seed_de_feature: '模型输入数据：评估 DE + labelAll 是否满足模型推理和验证指标计算要求。',
        unknown: '未知格式：系统暂不支持该文件的自动质量评估。'
      }
      return map[type] || '系统会根据数据类型自动选择质量评估流程。'
    },
    qualityTypeText(type) {
      const map = {
        raw_wave_quality: '原始信号质控',
        seed_extracted_features_integrity: '特征完整性检查',
        seed_de_feature_integrity: '模型输入检查',
        unknown_quality: '未知格式检查'
      }
      return map[type] || type || '-'
    },
    datasetTagType(type) {
      const map = {
        raw_wave: 'success',
        seed_extracted_features: 'warning',
        seed_de_feature: 'primary',
        unknown: 'info'
      }
      return map[type] || 'info'
    },
    scoreTagType(score) {
      const value = Number(score || 0)
      if (value >= 85) return 'success'
      if (value >= 70) return 'warning'
      if (value >= 50) return 'danger'
      return 'danger'
    },
    severityTag(severity) {
      const map = {
        info: 'info',
        success: 'success',
        warning: 'warning',
        error: 'danger'
      }
      return map[severity] || 'info'
    },
    levelText(level) {
      const map = {
        good: '质量良好',
        fair: '基本可用',
        warning: '存在风险',
        bad: '质量较差'
      }
      return map[level] || '-'
    },
    formatScore(score) {
      if (score === null || score === undefined) return '-'
      return Number(score).toFixed(1)
    },
    valueText(value) {
      if (value === null || value === undefined || value === '') return '-'
      if (typeof value === 'object') {
        try {
          return JSON.stringify(value)
        } catch (e) {
          return String(value)
        }
      }
      return String(value)
    },
    prettyJson(obj) {
      try {
        return JSON.stringify(obj, null, 2)
      } catch (e) {
        return String(obj)
      }
    }
  }
}
</script>

<style scoped>
.quality-page {
  width: 100%;
}

.page-card {
  border-radius: 12px;
}

.card-header,
.result-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.title {
  font-size: 18px;
  font-weight: 700;
  color: #1f2937;
}

.subtitle {
  margin-top: 6px;
  color: #6b7280;
  font-size: 13px;
}

.inner-card {
  border-radius: 10px;
  min-height: 520px;
}

.dataset-info {
  margin-top: 16px;
}

.detect-alert {
  margin-top: 12px;
}

.action-row {
  margin-top: 16px;
  display: flex;
  gap: 10px;
}

.option-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.score-panel {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 18px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid #e5e7eb;
}

.score-number {
  width: 96px;
  height: 96px;
  border-radius: 50%;
  background: #ecf5ff;
  color: #2563eb;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 28px;
  font-weight: 800;
}

.score-meta {
  flex: 1;
}

.score-title {
  font-size: 18px;
  font-weight: 700;
  color: #1f2937;
}

.score-summary {
  margin-top: 8px;
  color: #4b5563;
  line-height: 1.6;
}

.metric-row {
  margin-top: 14px;
}

.metric-box {
  padding: 12px;
  border-radius: 10px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
}

.metric-box span {
  display: block;
  color: #6b7280;
  font-size: 12px;
}

.metric-box b {
  display: block;
  margin-top: 6px;
  color: #111827;
  font-size: 14px;
}

.checks-table {
  margin-top: 8px;
}

.small-json {
  font-size: 12px;
  color: #4b5563;
  word-break: break-all;
}

.suggestion-item {
  margin-bottom: 8px;
}

.detail-collapse {
  margin-top: 14px;
}

.json-box {
  max-height: 360px;
  overflow: auto;
  padding: 12px;
  background: #111827;
  color: #e5e7eb;
  border-radius: 8px;
  font-size: 12px;
}
</style>
