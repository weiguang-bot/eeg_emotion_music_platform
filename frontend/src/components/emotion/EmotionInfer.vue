<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>脑电数据</el-breadcrumb-item>
      <el-breadcrumb-item>情绪识别</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card">
      <div slot="header">EEG 情绪识别</div>

      <el-alert
        type="info"
        show-icon
        :closable="false"
        title="请选择 EEG 数据后执行特征提取和情绪识别。系统会展示模型权重、输入形状、参数量、推理时间、验证指标等关键诊断信息。">
      </el-alert>

      <div class="page-toolbar top-gap">
        <el-select v-model="datasetId" filterable placeholder="请选择 EEG 数据" style="width: 560px">
          <el-option
            v-for="item in datasets"
            :key="item.id"
            :label="datasetLabel(item)"
            :value="item.id">
          </el-option>
        </el-select>
        <el-button icon="el-icon-refresh" @click="loadDatasets">刷新数据</el-button>
      </div>

      <el-form class="infer-form" label-width="130px" size="small">
        <el-row :gutter="16">
          <el-col :span="8">
            <el-form-item label="推理样本数">
              <el-input v-model="maxTrials" placeholder="0 表示使用全部样本"></el-input>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="自动提取特征">
              <el-switch v-model="autoExtract" active-text="开启" inactive-text="关闭"></el-switch>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="强制重载模型">
              <el-switch v-model="forceReloadModel" active-text="开启" inactive-text="关闭"></el-switch>
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>

      <div class="page-toolbar">
        <el-button type="success" :loading="featureLoading" @click="extractFeature">提取特征</el-button>
        <el-button type="primary" :loading="inferLoading" @click="inferEmotion">情绪识别</el-button>
        <el-button icon="el-icon-delete" @click="clearResult">清空结果</el-button>
      </div>

      <el-alert
        class="top-gap"
        type="warning"
        show-icon
        :closable="false"
        title="推荐上传训练同源 DE 文件；如果是原始 EEG，后端会按已实现的特征流程处理，但和训练特征可能不完全一致。">
      </el-alert>
    </el-card>

    <el-card v-if="featureResult" class="page-card">
      <div slot="header">特征提取结果</div>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="特征类型">{{ featureResult.feature_type || '-' }}</el-descriptions-item>
        <el-descriptions-item label="输入形状">{{ featureResult.shape_info || shapeText(featureResult.model_input_shape) || '-' }}</el-descriptions-item>
        <el-descriptions-item label="缓存路径" :span="2">{{ featureResult.feature_path || '-' }}</el-descriptions-item>
        <el-descriptions-item label="原始特征形状">{{ shapeText(featureResult.raw_feature_shape) || '-' }}</el-descriptions-item>
        <el-descriptions-item label="归一化方式">{{ featureResult.normalization || '-' }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card v-if="emotionResult" class="page-card">
      <div slot="header" class="card-header-line">
        <span>情绪识别结果</span>
        <el-tag type="success" v-if="diagnostics.checkpoint_loaded">权重已加载</el-tag>
        <el-tag type="danger" v-else>权重未加载</el-tag>
      </div>

      <div class="metric-grid">
        <div class="metric-box highlight">
          <div class="metric-label">情绪标签</div>
          <div class="metric-value">{{ emotionResult.emotion_label || '-' }}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">置信度</div>
          <div class="metric-value">{{ fmt(emotionResult.confidence, 4) }}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Valence</div>
          <div class="metric-value">{{ fmt(emotionResult.valence, 4) }}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">Arousal</div>
          <div class="metric-value">{{ fmt(emotionResult.arousal, 4) }}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">风险等级</div>
          <div class="metric-value">{{ emotionResult.risk_level || '-' }}</div>
        </div>
        <div class="metric-box">
          <div class="metric-label">模型版本</div>
          <div class="metric-value small-value">{{ emotionResult.model_version || '-' }}</div>
        </div>
      </div>

      <el-alert
        class="result-alert"
        type="success"
        show-icon
        :closable="false"
        :title="emotionResult.explanation || '识别完成'">
      </el-alert>

      <el-row :gutter="16" class="section-row">
        <el-col :span="12">
          <el-card shadow="never" class="inner-card">
            <div slot="header">类别概率</div>
            <el-table v-if="probabilityRows.length" :data="probabilityRows" border size="small">
              <el-table-column prop="label" label="类别" width="120"></el-table-column>
              <el-table-column label="概率">
                <template slot-scope="scope">
                  <div class="prob-row">
                    <el-progress :percentage="scope.row.percent" :stroke-width="12" :show-text="false"></el-progress>
                    <span class="prob-text">{{ fmt(scope.row.prob, 4) }}</span>
                  </div>
                </template>
              </el-table-column>
            </el-table>
            <el-empty v-else description="暂无概率信息"></el-empty>
          </el-card>
        </el-col>

        <el-col :span="12">
          <el-card shadow="never" class="inner-card">
            <div slot="header">4.mat 带标签验证指标</div>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="逐样本 ACC">{{ fmt(validationMetrics.sample_level_acc, 4) }}</el-descriptions-item>
              <el-descriptions-item label="Macro-F1">{{ fmt(validationMetrics.sample_level_macro_f1, 4) }}</el-descriptions-item>
              <el-descriptions-item label="说明">{{ validationMetrics.note || '正式系统推理不一定有标签，只有带 labelAll 的文件才会显示验证指标。' }}</el-descriptions-item>
            </el-descriptions>
          </el-card>
        </el-col>
      </el-row>
    </el-card>

    <el-card v-if="emotionResult" class="page-card">
      <div slot="header">模型与权重诊断信息</div>
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="运行设备">{{ diagnostics.device || '-' }}</el-descriptions-item>
        <el-descriptions-item label="权重是否加载">{{ boolText(diagnostics.checkpoint_loaded) }}</el-descriptions-item>
        <el-descriptions-item label="兼容权重键数量">{{ diagnostics.compatible_checkpoint_keys === undefined ? '-' : diagnostics.compatible_checkpoint_keys }}</el-descriptions-item>
        <el-descriptions-item label="跳过权重键数量">{{ diagnostics.skipped_checkpoint_keys === undefined ? '-' : diagnostics.skipped_checkpoint_keys }}</el-descriptions-item>
        <el-descriptions-item label="参数量">{{ diagnostics.parameter_count || '-' }}</el-descriptions-item>
        <el-descriptions-item label="参数量(M)">{{ fmt(diagnostics.parameter_count_million, 4) }}</el-descriptions-item>
        <el-descriptions-item label="模型大小(MB)">{{ fmt(diagnostics.model_size_mb, 4) }}</el-descriptions-item>
        <el-descriptions-item label="类别标签">{{ labelText }}</el-descriptions-item>
        <el-descriptions-item label="权重路径" :span="2">{{ diagnostics.checkpoint_path || '-' }}</el-descriptions-item>
      </el-descriptions>

      <el-divider content-position="left">模型配置</el-divider>
      <el-descriptions :column="4" border size="small">
        <el-descriptions-item label="通道数">{{ modelConfig.num_channels || '-' }}</el-descriptions-item>
        <el-descriptions-item label="频带数">{{ modelConfig.num_freq_bands || '-' }}</el-descriptions-item>
        <el-descriptions-item label="类别数">{{ modelConfig.n_classes || '-' }}</el-descriptions-item>
        <el-descriptions-item label="嵌入维度">{{ modelConfig.emb_size || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Mixer 深度">{{ modelConfig.depth || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Token MLP">{{ modelConfig.token_mlp_dim || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Feature MLP">{{ modelConfig.feature_mlp_dim || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Dropout">{{ modelConfig.drop_p === undefined ? '-' : modelConfig.drop_p }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <el-card v-if="emotionResult" class="page-card">
      <div slot="header">特征、样本与耗时信息</div>
      <el-row :gutter="16">
        <el-col :span="12">
          <el-card shadow="never" class="inner-card">
            <div slot="header">输入特征信息</div>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="特征文件">{{ diagnostics.feature_path || '-' }}</el-descriptions-item>
              <el-descriptions-item label="源 EEG 文件">{{ featureMeta.source_file || '-' }}</el-descriptions-item>
              <el-descriptions-item label="特征类型">{{ featureMeta.feature_type || '-' }}</el-descriptions-item>
              <el-descriptions-item label="原始特征形状">{{ shapeText(featureMeta.raw_feature_shape) || '-' }}</el-descriptions-item>
              <el-descriptions-item label="模型输入形状">{{ shapeText(featureMeta.model_input_shape) || '-' }}</el-descriptions-item>
              <el-descriptions-item label="归一化">{{ featureMeta.normalization || '-' }}</el-descriptions-item>
              <el-descriptions-item label="是否有标签">{{ boolText(featureMeta.label_available) }}</el-descriptions-item>
              <el-descriptions-item label="读取变量">{{ loadMeta.selected_key || '-' }}</el-descriptions-item>
              <el-descriptions-item label="标签变量">{{ loadMeta.label_key || '-' }}</el-descriptions-item>
            </el-descriptions>
          </el-card>
        </el-col>

        <el-col :span="12">
          <el-card shadow="never" class="inner-card">
            <div slot="header">样本与推理耗时</div>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="总样本数">{{ sampleMeta.total_trials === undefined ? '-' : sampleMeta.total_trials }}</el-descriptions-item>
              <el-descriptions-item label="实际推理样本数">{{ sampleMeta.used_trials === undefined ? '-' : sampleMeta.used_trials }}</el-descriptions-item>
              <el-descriptions-item label="是否抽样">{{ boolText(sampleMeta.sampled) }}</el-descriptions-item>
              <el-descriptions-item label="特征加载(ms)">{{ fmt(timingMs.feature_load, 3) }}</el-descriptions-item>
              <el-descriptions-item label="模型推理(ms)">{{ fmt(timingMs.model_inference, 3) }}</el-descriptions-item>
              <el-descriptions-item label="总耗时(ms)">{{ fmt(timingMs.total, 3) }}</el-descriptions-item>
              <el-descriptions-item label="单样本(ms)">{{ fmt(timingMs.ms_per_sample, 6) }}</el-descriptions-item>
            </el-descriptions>
          </el-card>
        </el-col>
      </el-row>
    </el-card>

    <el-card v-if="emotionResult" class="page-card">
      <div slot="header">原始诊断 JSON</div>
      <pre class="json-box">{{ prettyDiagnostics }}</pre>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'EmotionInfer',
  data () {
    return {
      datasets: [],
      datasetId: '',
      autoExtract: true,
      forceReloadModel: false,
      maxTrials: '0',
      featureLoading: false,
      inferLoading: false,
      featureResult: null,
      emotionResult: null
    }
  },
  computed: {
    diagnostics () {
      return (this.emotionResult && this.emotionResult.diagnostics) ? this.emotionResult.diagnostics : {}
    },
    modelConfig () {
      return this.diagnostics.model_config || {}
    },
    featureMeta () {
      return this.diagnostics.feature_meta || {}
    },
    loadMeta () {
      return this.featureMeta.load_meta || {}
    },
    sampleMeta () {
      return this.diagnostics.sample_meta || {}
    },
    timingMs () {
      return this.diagnostics.timing_ms || {}
    },
    validationMetrics () {
      return this.diagnostics.validation_metrics || {}
    },
    labelText () {
      const labels = this.diagnostics.labels
      return Array.isArray(labels) ? labels.join(' / ') : '-'
    },
    probabilityRows () {
      const probs = this.diagnostics.probabilities
      if (!probs) return []
      return Object.keys(probs).map(k => {
        const value = Number(probs[k]) || 0
        return {
          label: k,
          prob: value,
          percent: Math.max(0, Math.min(100, Math.round(value * 10000) / 100))
        }
      })
    },
    prettyDiagnostics () {
      try {
        return JSON.stringify(this.diagnostics, null, 2)
      } catch (e) {
        return '{}'
      }
    }
  },
  created () {
    this.loadDatasets()
  },
  methods: {
    datasetLabel (item) {
      const name = item.original_filename || item.filename || item.name || `数据 ${item.id}`
      const subject = item.subject || item.subject_id || '未知被试'
      const status = item.status || 'uploaded'
      return `${name}｜${subject}｜${status}`
    },
    async loadDatasets () {
      try {
        const resp = await this.$http.get('/eeg/list')
        const data = this.$unwrap(resp)
        this.datasets = Array.isArray(data) ? data : (data && data.items ? data.items : [])
      } catch (e) {
        this.$msg.error('EEG 数据列表加载失败')
      }
    },
    async extractFeature () {
      if (!this.datasetId) return this.$msg.warning('请先选择 EEG 数据')
      this.featureLoading = true
      try {
        const resp = await this.$http.post(`/features/extract/${this.datasetId}`)
        this.featureResult = this.$unwrap(resp)
        this.$okMsg('特征提取完成')
      } finally {
        this.featureLoading = false
      }
    },
    async inferEmotion () {
      if (!this.datasetId) return this.$msg.warning('请先选择 EEG 数据')
      this.inferLoading = true
      try {
        const payload = {
          auto_extract_feature: this.autoExtract,
          force_reload_model: this.forceReloadModel,
          max_trials: this.parseMaxTrials()
        }
        const resp = await this.$http.post(`/emotion/infer/${this.datasetId}`, payload)
        this.emotionResult = this.$unwrap(resp)
        if (this.emotionResult && this.emotionResult.feature_created_on_the_fly) {
          this.$msg.success('已自动提取特征并完成情绪识别')
        } else {
          this.$okMsg('情绪识别完成')
        }
      } finally {
        this.inferLoading = false
      }
    },
    parseMaxTrials () {
      const n = parseInt(this.maxTrials, 10)
      if (isNaN(n) || n < 0) return 0
      return n
    },
    clearResult () {
      this.featureResult = null
      this.emotionResult = null
    },
    fmt (value, digits) {
      if (value === null || value === undefined || value === '') return '-'
      const n = Number(value)
      if (isNaN(n)) return value
      return n.toFixed(digits === undefined ? 4 : digits)
    },
    boolText (value) {
      if (value === true) return '是'
      if (value === false) return '否'
      return '-'
    },
    shapeText (value) {
      if (!value) return ''
      if (Array.isArray(value)) return '[' + value.join(', ') + ']'
      return String(value)
    }
  }
}
</script>

<style scoped>
.top-gap {
  margin-top: 14px;
}
.infer-form {
  margin-top: 18px;
  padding: 12px 12px 0;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  background: #fafcff;
}
.card-header-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.result-alert {
  margin-top: 16px;
}
.section-row {
  margin-top: 16px;
}
.inner-card {
  margin-bottom: 16px;
}
.metric-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(120px, 1fr));
  gap: 12px;
}
.metric-box {
  padding: 14px;
  border: 1px solid #e6ecf5;
  border-radius: 10px;
  background: #f8fbff;
}
.metric-box.highlight {
  background: #ecf5ff;
  border-color: #b3d8ff;
}
.metric-label {
  font-size: 13px;
  color: #7a8797;
  margin-bottom: 8px;
}
.metric-value {
  font-size: 20px;
  font-weight: 700;
  color: #1f2d3d;
  word-break: break-all;
}
.small-value {
  font-size: 13px;
  line-height: 20px;
}
.prob-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.prob-row .el-progress {
  flex: 1;
}
.prob-text {
  width: 80px;
  text-align: right;
  font-weight: 600;
  color: #303133;
}
.json-box {
  max-height: 360px;
  overflow: auto;
  padding: 12px;
  border-radius: 8px;
  background: #1f2937;
  color: #e5e7eb;
  font-size: 12px;
  line-height: 1.6;
}
@media (max-width: 1200px) {
  .metric-grid {
    grid-template-columns: repeat(3, minmax(120px, 1fr));
  }
}
</style>
