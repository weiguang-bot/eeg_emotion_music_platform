<template>
  <div>
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>脑电数据</el-breadcrumb-item>
      <el-breadcrumb-item>数据接入</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card v-if="showUploadCard" class="page-card">
      <div slot="header">上传 EEG 数据</div>

      <el-form ref="uploadFormRef" :model="uploadForm" label-width="100px">
        <el-row :gutter="18">
          <el-col :span="8">
            <el-form-item label="被试编号">
              <el-input v-model="uploadForm.subject" placeholder="例如：S04、4.mat 或 jl_eeg1"></el-input>
            </el-form-item>
          </el-col>

          <el-col :span="8">
            <el-form-item label="Session">
              <el-select v-model="uploadForm.session" placeholder="请选择 session" clearable style="width: 100%">
                <el-option label="session1" value="1"></el-option>
                <el-option label="session2" value="2"></el-option>
                <el-option label="session3" value="3"></el-option>
              </el-select>
            </el-form-item>
          </el-col>

          <el-col v-if="canBindProject" :span="8">
            <el-form-item label="实验项目">
              <el-select v-model="uploadForm.project_id" clearable filterable placeholder="可选：绑定项目" style="width: 100%" @change="handleUploadProjectChange">
                <el-option v-for="item in projects" :key="item.id" :label="projectLabel(item)" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>

          <el-col v-if="canBindProject" :span="8">
            <el-form-item label="被试档案">
              <el-select v-model="uploadForm.subject_id" clearable filterable placeholder="可选：绑定被试" style="width: 100%">
                <el-option v-for="item in subjects" :key="item.id" :label="subjectLabel(item)" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>

          <el-col :span="8">
            <el-form-item label="数据说明">
              <el-input v-model="uploadForm.description" placeholder="选填，如原始 EEG、SEED 特征或模型验证数据"></el-input>
            </el-form-item>
          </el-col>
        </el-row>

        <el-upload
          class="eeg-uploader"
          drag
          action=""
          :auto-upload="false"
          :limit="1"
          :file-list="fileList"
          :on-change="handleFileChange"
          :on-remove="handleFileRemove"
        >
          <i class="el-icon-upload"></i>
          <div class="el-upload__text">将 EEG 文件拖到此处，或 <em>点击选择</em></div>
          <div class="el-upload__tip" slot="tip">
            支持原始 EEG 波形、SEED 科研验证数据和模型验证数据。系统会自动识别类型，并选择合适的可视化方式。
          </div>
        </el-upload>

        <div class="page-toolbar upload-actions">
          <el-button type="primary" icon="el-icon-upload" :loading="uploading" @click="submitUpload">
            上传数据
          </el-button>
          <el-button icon="el-icon-refresh" @click="loadDatasets">
            刷新数据列表
          </el-button>
        </div>
      </el-form>
    </el-card>

    <el-card ref="visualCardRef" class="page-card eeg-preview-card">
      <div slot="header" class="card-header-row">
        <div>
          <div class="card-title">EEG 数据可视化</div>
          <div class="card-subtitle">
            原始波形数据可显示波形和 PSD；SEED 特征/DE 数据自动切换为通道×频带热力图、频带统计和 trial 趋势。
          </div>
        </div>
        <el-tag type="info">Dynamic EEG Visualization</el-tag>
      </div>

      <div class="preview-toolbar">
        <el-select
          v-model="previewDatasetId"
          filterable
          placeholder="请选择需要可视化的 EEG 数据"
          class="dataset-select"
          @change="handlePreviewDatasetChange"
        >
          <el-option
            v-for="item in datasets"
            :key="item.id"
            :label="datasetLabel(item)"
            :value="item.id"
          >
            <div class="dataset-option">
              <span>{{ item.filename }}</span>
              <el-tag size="mini" :type="datasetTagType(item.dataset_type)">
                {{ item.display_type || datasetTypeText(item.dataset_type) }}
              </el-tag>
            </div>
          </el-option>
        </el-select>

        <el-select v-model="visualType" placeholder="可视化方式" class="visual-select" @change="handleVisualTypeChange">
          <el-option
            v-for="option in visualOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value"
          />
        </el-select>

        <el-select
          v-if="selectedDatasetType === 'raw_wave'"
          v-model="previewMaxChannels"
          placeholder="通道数"
          class="small-select"
        >
          <el-option label="显示 16 通道" :value="16"></el-option>
          <el-option label="显示 32 通道" :value="32"></el-option>
          <el-option label="显示 62 通道" :value="62"></el-option>
        </el-select>

        <el-select
          v-if="selectedDatasetType === 'raw_wave' && visualType !== 'psd'"
          v-model="previewMaxPoints"
          placeholder="绘图精度"
          class="small-select"
        >
          <el-option label="低精度（1200点/通道）" :value="1200"></el-option>
          <el-option label="中精度（2500点/通道）" :value="2500"></el-option>
          <el-option label="高精度（5000点/通道）" :value="5000"></el-option>
        </el-select>

        <el-button type="primary" icon="el-icon-view" :loading="previewLoading" @click="loadPreview()">
          生成可视化
        </el-button>

        <el-button icon="el-icon-refresh" @click="loadDatasets">
          刷新数据
        </el-button>
      </div>

      <el-alert
        v-if="selectedDataset"
        :title="visualHelpText"
        type="info"
        show-icon
        :closable="false"
        class="preview-alert"
      />

      <el-alert
        v-if="previewError"
        :title="previewError"
        type="error"
        show-icon
        :closable="false"
        class="preview-alert"
      />

      <el-empty
        v-if="!eegPreview && !previewLoading"
        description="暂无 EEG 可视化，请先上传数据，或从数据列表中点击“预览”。"
      />

      <div v-if="eegPreview" class="preview-layout">
        <div class="wave-panel">
          <div class="preview-title-row">
            <div>
              <div class="preview-main-title">{{ mainVisualTitle }}</div>
              <div class="preview-sub-title">
                {{ eegPreview.filename }} ｜ 数据类型：{{ datasetTypeText(eegPreview.dataset_type) }} ｜ 可视化：{{ visualTypeText(eegPreview.visual_type) }}
              </div>
            </div>
            <div class="tag-group">
              <el-tag size="mini" type="primary">{{ datasetTypeText(eegPreview.dataset_type) }}</el-tag>
              <el-tag v-if="eegPreview.srate" size="mini" type="info">{{ eegPreview.srate }} Hz</el-tag>
              <el-tag v-if="eegPreview.feature_shape" size="mini" type="success">特征 {{ featureShapeText }}</el-tag>
              <el-tag v-if="eegPreview.preview_shape" size="mini" type="success">预览 {{ eegPreview.preview_shape[0] }}×{{ eegPreview.preview_shape[1] }}</el-tag>
            </div>
          </div>

          <div ref="eegChartRef" class="eeg-chart"></div>

          <div class="axis-tip">
            {{ axisTipText }}
          </div>
        </div>

        <div class="head-panel">
          <div class="preview-main-title">{{ sideVisualTitle }}</div>
          <div ref="headChartRef" class="head-chart"></div>

          <div class="meta-list">
            <div class="meta-item">
              <span>数据类型</span>
              <b>{{ datasetTypeText(eegPreview.dataset_type) }}</b>
            </div>
            <div class="meta-item">
              <span>可视化方式</span>
              <b>{{ visualTypeText(eegPreview.visual_type) }}</b>
            </div>
            <div v-if="eegPreview.channel_count" class="meta-item">
              <span>通道总数</span>
              <b>{{ eegPreview.channel_count }}</b>
            </div>
            <div v-if="eegPreview.sample_count" class="meta-item">
              <span>采样点数</span>
              <b>{{ eegPreview.sample_count }}</b>
            </div>
            <div v-if="eegPreview.feature_shape" class="meta-item">
              <span>特征形状</span>
              <b>{{ featureShapeText }}</b>
            </div>
            <div v-if="labelDistributionText" class="meta-item">
              <span>标签分布</span>
              <b>{{ labelDistributionText }}</b>
            </div>
          </div>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'EegDataUpload',

  data () {
    return {
      uploadForm: {
        subject: '',
        session: '',
        description: '',
        project_id: '',
        subject_id: ''
      },
      fileList: [],
      currentFile: null,
      uploading: false,

      datasets: [],
      projects: [],
      subjects: [],
      listLoading: false,

      previewDatasetId: '',
      visualType: 'auto',
      previewMaxChannels: 32,
      previewMaxPoints: 1200,
      previewLoading: false,
      previewError: '',
      eegPreview: null,

      eegChart: null,
      headChart: null,
      previewRequestId: 0
    }
  },

  computed: {
    currentRole () {
      const text = localStorage.getItem('user') || sessionStorage.getItem('user') || '{}'
      try { return (JSON.parse(text).role || 'user') } catch (e) { return 'user' }
    },

    canBindProject () {
      return this.currentRole === 'researcher'
    },

    showUploadCard () {
      return this.$route.path === '/data/upload'
    },

    selectedDataset () {
      return this.datasets.find(item => item.id === this.previewDatasetId) || null
    },

    selectedDatasetType () {
      return this.selectedDataset ? this.selectedDataset.dataset_type : ''
    },

    visualOptions () {
      const rawOptions = [
        { label: '自动推荐', value: 'auto' },
        { label: '原始波形图', value: 'waveform' },
        { label: 'PSD 频谱图', value: 'psd' }
      ]

      const featureOptions = [
        { label: '自动推荐', value: 'auto' },
        { label: '通道×频带热力图', value: 'feature_heatmap' },
        { label: '五频带统计图', value: 'band_summary' },
        { label: 'trial / 分段趋势图', value: 'trial_trend' },
        { label: '标签分布图', value: 'label_distribution' }
      ]

      if (this.selectedDatasetType === 'raw_wave') return rawOptions
      if (this.selectedDatasetType === 'seed_extracted_features') return featureOptions
      if (this.selectedDatasetType === 'seed_de_feature') {
        return featureOptions.filter(item => item.value !== 'trial_trend')
      }
      return [{ label: '自动推荐', value: 'auto' }]
    },

    mainVisualTitle () {
      if (!this.eegPreview) return 'EEG 数据可视化'
      return this.eegPreview.title || this.visualTypeText(this.eegPreview.visual_type)
    },

    sideVisualTitle () {
      if (!this.eegPreview) return '统计信息'
      if (this.eegPreview.visual_type === 'waveform') return '通道强度示意'
      if (this.eegPreview.visual_type === 'psd') return '频带能量概览'
      if (this.eegPreview.visual_type === 'label_distribution') return '标签数量'
      return '频带 / 标签统计'
    },

    axisTipText () {
      if (!this.eegPreview) return ''
      if (this.eegPreview.visual_type === 'waveform') {
        return '横轴为时间或采样点；纵轴为通道错位显示。网页显示只做降采样和视觉错位，不改变原始文件。'
      }
      if (this.eegPreview.visual_type === 'psd') {
        return '横轴为频率 Hz，纵轴为功率谱密度 dB/Hz，可用于观察频域结构、工频干扰和高频噪声。'
      }
      if (this.eegPreview.visual_type === 'feature_heatmap') {
        return '横轴为 Delta/Theta/Alpha/Beta/Gamma 五个频带，纵轴为 62 个通道，颜色表示平均 DE/de_LDS 特征值。'
      }
      if (this.eegPreview.visual_type === 'band_summary') {
        return '柱状图表示五个频带的平均特征强度，适合快速查看频带能量差异。'
      }
      if (this.eegPreview.visual_type === 'trial_trend') {
        return '横轴为 trial 或分段编号，折线表示不同频带特征随 trial 的变化趋势。'
      }
      if (this.eegPreview.visual_type === 'label_distribution') {
        return '展示带标签数据中各情绪类别的样本数量。普通无标签原始数据不会显示验证标签分布。'
      }
      return ''
    },

    visualHelpText () {
      const type = this.selectedDatasetType
      if (type === 'raw_wave') {
        return '当前数据是原始波形：建议查看“原始波形图”或“PSD 频谱图”。'
      }
      if (type === 'seed_extracted_features') {
        return '当前数据是科研验证特征：不再显示原始波形，建议查看“通道×频带热力图”或“trial 趋势图”。'
      }
      if (type === 'seed_de_feature') {
        return '当前数据是模型输入特征：不再显示原始波形，建议查看“通道×频带热力图”和“五频带统计图”。'
      }
      return '系统会根据数据类型自动选择合适的可视化方式。'
    },

    featureShapeText () {
      if (!this.eegPreview || !Array.isArray(this.eegPreview.feature_shape)) return '-'
      return '[' + this.eegPreview.feature_shape.join(' × ') + ']'
    },

    labelDistributionText () {
      if (!this.eegPreview || !this.eegPreview.label_distribution) return ''
      return Object.keys(this.eegPreview.label_distribution)
        .map(key => `${key}:${this.eegPreview.label_distribution[key]}`)
        .join('，')
    }
  },

  mounted () {
    window.addEventListener('resize', this.resizeCharts)
    this.initPage()
  },

  beforeDestroy () {
    window.removeEventListener('resize', this.resizeCharts)
    this.disposeCharts()
  },

  methods: {
    /**
     * 页面初始化：
     * 1. 加载数据下拉列表；
     * 2. 如果从数据列表页面跳转过来，读取 previewDatasetId / visualType；
     * 3. 自动滚动到可视化卡片并生成图表。
     */
    async initPage () {
      if (this.canBindProject) {
        await this.loadProjects()
        await this.loadSubjects()
      }
      await this.loadDatasets()

      const query = this.$route.query || {}
      const previewDatasetId = query.previewDatasetId
      const visualType = query.visualType || 'auto'

      if (previewDatasetId) {
        const numericId = Number(previewDatasetId)
        this.previewDatasetId = Number.isNaN(numericId) ? previewDatasetId : numericId
        this.visualType = visualType

        this.$nextTick(() => {
          this.scrollToVisualCard()
          this.loadPreview(this.previewDatasetId)
        })
      }
    },

    /**
     * 从“数据列表”点击可视化跳转过来后，自动滚动到 EEG 数据可视化区域。
     */
    scrollToVisualCard () {
      const card = this.$refs.visualCardRef
      const el = card && card.$el ? card.$el : card
      if (el && el.scrollIntoView) {
        el.scrollIntoView({
          behavior: 'smooth',
          block: 'start'
        })
      }
    },

    resizeCharts () {
      if (this.eegChart) this.eegChart.resize()
      if (this.headChart) this.headChart.resize()
    },

    disposeCharts () {
      if (this.eegChart) {
        this.eegChart.dispose()
        this.eegChart = null
      }

      if (this.headChart) {
        this.headChart.dispose()
        this.headChart = null
      }
    },

    resetPreviewView () {
      this.eegPreview = null
      this.previewError = ''
      this.disposeCharts()
    },

    handleFileChange (file, fileList) {
      this.fileList = fileList.slice(-1)
      this.currentFile = file.raw
    },

    handleFileRemove () {
      this.fileList = []
      this.currentFile = null
    },

    async submitUpload () {
      if (!this.currentFile) {
        this.$msg.warning('请先选择 EEG 数据文件')
        return
      }

      const formData = new FormData()
      formData.append('file', this.currentFile)
      formData.append('subject_code', this.uploadForm.subject || 'S001')
      formData.append('session_name', this.uploadForm.session ? `session-${this.uploadForm.session}` : 'session-1')
      formData.append('label_info', this.uploadForm.description || '')
      if (this.uploadForm.project_id) formData.append('project_id', this.uploadForm.project_id)
      if (this.uploadForm.subject_id) formData.append('subject_id', this.uploadForm.subject_id)

      this.uploading = true

      try {
        const resp = await this.$http.post('/eeg/upload', formData, {
          headers: {
            'Content-Type': 'multipart/form-data'
          }
        })

        const data = this.$unwrap(resp)
        this.$msg.success('脑电数据上传成功，系统已自动识别类型')

        this.fileList = []
        this.currentFile = null

        await this.loadDatasets()

        if (data && data.dataset_id) {
          this.previewDatasetId = data.dataset_id
          this.visualType = 'auto'
          this.loadPreview(data.dataset_id)
        }
      } catch (e) {
        const msg = this.pickErrorMessage(e)
        this.$msg.error(msg || '脑电数据上传失败')
      } finally {
        this.uploading = false
      }
    },

    projectLabel (item) {
      return item ? `${item.name || '未命名项目'}（${item.code || item.id}）` : ''
    },

    subjectLabel (item) {
      if (!item) return ''
      const projectText = item.project_name || item.project_names || ''
      return `${item.subject_code || item.id}${item.name ? '｜' + item.name : ''}${projectText ? '｜' + projectText : ''}`
    },

    async loadProjects () {
      try {
        const resp = await this.$http.get('/research/projects/options')
        const data = this.$unwrap(resp)
        this.projects = Array.isArray(data) ? data : []
      } catch (e) {
        this.projects = []
      }
    },

    async loadSubjects (projectId) {
      try {
        const url = projectId
          ? `/research/projects/${projectId}/subjects`
          : '/research/subjects'

        const resp = await this.$http.get(url)
        const data = this.$unwrap(resp)
        this.subjects = Array.isArray(data) ? data : []
      } catch (e) {
        this.subjects = []
      }
    },

    async handleUploadProjectChange (projectId) {
      this.uploadForm.subject_id = ''
      await this.loadSubjects(projectId)
    },

    async loadDatasets () {
      this.listLoading = true

      try {
        const resp = await this.$http.get('/eeg/list')
        const data = this.$unwrap(resp)
        this.datasets = Array.isArray(data) ? data : []

        if (!this.previewDatasetId && this.datasets.length) {
          this.previewDatasetId = this.datasets[0].id
        }
      } catch (e) {
        this.$msg.error('EEG 数据列表加载失败')
      } finally {
        this.listLoading = false
      }
    },

    datasetLabel (item) {
      if (!item) return ''
      const subject = item.subject_code || '未知被试'
      const session = item.session_name || '未知 session'
      const typeText = item.display_type || this.datasetTypeText(item.dataset_type)
      return `#${item.id}｜${item.filename}｜${typeText}｜${subject}｜${session}`
    },

    datasetTypeText (type) {
      const map = {
        raw_wave: '原始波形',
        seed_extracted_features: '科研验证数据',
        seed_de_feature: '模型验证数据',
        unknown: '未知格式'
      }
      return map[type] || type || '未知格式'
    },

    datasetTagType (type) {
      const map = {
        raw_wave: 'success',
        seed_extracted_features: 'warning',
        seed_de_feature: 'primary',
        unknown: 'info'
      }
      return map[type] || 'info'
    },

    visualTypeText (type) {
      const map = {
        auto: '自动推荐',
        waveform: '原始波形图',
        psd: 'PSD 频谱图',
        feature_heatmap: '通道×频带热力图',
        band_summary: '五频带统计图',
        trial_trend: 'trial / 分段趋势图',
        label_distribution: '标签分布图'
      }
      return map[type] || type || '-'
    },

    handlePreviewDatasetChange () {
      this.visualType = 'auto'
      this.resetPreviewView()
    },

    handleVisualTypeChange () {
      this.resetPreviewView()
    },

    openPreview (row) {
      if (!row || !row.id) return
      this.previewDatasetId = row.id
      this.visualType = 'auto'
      this.resetPreviewView()
      this.loadPreview(row.id)
    },

    async loadPreview (datasetId) {
      const targetId = datasetId || this.previewDatasetId

      if (!targetId) {
        this.$msg.warning('请先选择需要可视化的 EEG 数据')
        return
      }

      const currentRequestId = ++this.previewRequestId

      this.previewLoading = true
      this.previewError = ''
      this.eegPreview = null
      this.disposeCharts()

      try {
        const resp = await this.$http.get(`/eeg/preview/${targetId}`, {
          params: {
            visual_type: this.visualType,
            max_channels: this.previewMaxChannels,
            max_points: this.previewMaxPoints,
            t: Date.now()
          }
        })

        if (currentRequestId !== this.previewRequestId) return

        this.eegPreview = this.$unwrap(resp)

        this.$nextTick(() => {
          this.renderMainChart()
          this.renderSideChart()
        })
      } catch (e) {
        if (currentRequestId !== this.previewRequestId) return

        console.error('[EEG VISUAL ERROR]', e && e.response ? e.response.data : e)

        const msg = this.pickErrorMessage(e)
        this.previewError = msg || 'EEG 数据可视化失败'
        this.$msg.error(this.previewError)
      } finally {
        if (currentRequestId === this.previewRequestId) {
          this.previewLoading = false
        }
      }
    },

    pickErrorMessage (e) {
      if (!e || !e.response || !e.response.data) return ''
      const data = e.response.data
      return data.message || data.msg || data.error || ''
    },

    renderMainChart () {
      if (!this.eegPreview) return

      if (this.eegPreview.visual_type === 'waveform') return this.renderWaveformChart()
      if (this.eegPreview.visual_type === 'psd') return this.renderPsdChart()
      if (this.eegPreview.visual_type === 'feature_heatmap') return this.renderFeatureHeatmap()
      if (this.eegPreview.visual_type === 'band_summary') return this.renderBandSummary()
      if (this.eegPreview.visual_type === 'trial_trend') return this.renderTrialTrend()
      if (this.eegPreview.visual_type === 'label_distribution') return this.renderLabelDistributionMain()
    },

    renderSideChart () {
      if (!this.eegPreview) return

      if (this.eegPreview.visual_type === 'waveform') return this.renderHeadChart()
      if (this.eegPreview.visual_type === 'psd') return this.renderPsdBandChart()
      if (this.eegPreview.visual_type === 'feature_heatmap') return this.renderBandMiniBar()
      if (this.eegPreview.visual_type === 'band_summary') return this.renderTopChannelsChart()
      if (this.eegPreview.visual_type === 'trial_trend') return this.renderTrialLabelChart()
      if (this.eegPreview.visual_type === 'label_distribution') return this.renderLabelDistributionSide()
    },

    ensureMainChart () {
      const chartDom = this.$refs.eegChartRef
      if (!chartDom) return null
      this.eegChart = echarts.init(chartDom)
      return this.eegChart
    },

    ensureSideChart () {
      const chartDom = this.$refs.headChartRef
      if (!chartDom) return null
      this.headChart = echarts.init(chartDom)
      return this.headChart
    },

    renderWaveformChart () {
      const chart = this.ensureMainChart()
      if (!chart || !this.eegPreview) return

      const channels = Array.isArray(this.eegPreview.channels) ? this.eegPreview.channels : []
      const xAxis = Array.isArray(this.eegPreview.x_axis) ? this.eegPreview.x_axis : []
      const channelCount = channels.length

      const series = channels.map((channel, index) => {
        const values = Array.isArray(channel.values) ? channel.values : []
        const mean = Number(channel.mean || 0)
        const std = Math.max(Number(channel.std || 1), 1e-6)
        const offset = channelCount - index
        const scale = 0.36

        return {
          name: channel.name,
          type: 'line',
          showSymbol: false,
          smooth: false,
          sampling: 'lttb',
          lineStyle: {
            width: 1,
            opacity: 0.76
          },
          emphasis: {
            focus: 'series'
          },
          data: values.map((raw, pointIndex) => {
            const x = xAxis[pointIndex] !== undefined ? xAxis[pointIndex] : pointIndex
            const visualY = ((Number(raw || 0) - mean) / std) * scale + offset
            return [x, visualY, Number(raw || 0), channel.name]
          })
        }
      })

      chart.setOption({
        animation: false,
        title: {
          text: 'Raw EEG Signal',
          left: 'center',
          top: 0,
          textStyle: { fontSize: 16, fontWeight: 'bold' }
        },
        tooltip: {
          trigger: 'axis',
          confine: true,
          formatter: params => {
            if (!params || !params.length) return ''
            const xValue = params[0].data ? params[0].data[0] : ''
            let html = `${this.eegPreview.x_label}: ${xValue}<br/>`
            params.slice(0, 12).forEach(item => {
              const data = item.data || []
              html += `${item.marker}${item.seriesName}: ${Number(data[2] || 0).toFixed(3)}<br/>`
            })
            if (params.length > 12) html += `... 共 ${params.length} 个通道`
            return html
          }
        },
        legend: {
          type: 'scroll',
          top: 28,
          left: 10,
          right: 10,
          height: 38,
          selectedMode: false,
          textStyle: { fontSize: 10 }
        },
        grid: { left: 68, right: 28, top: 78, bottom: 66 },
        dataZoom: [{ type: 'inside', throttle: 60 }, { type: 'slider', height: 18, bottom: 24 }],
        xAxis: {
          type: 'value',
          name: this.eegPreview.x_label || 'Sample Index',
          nameLocation: 'middle',
          nameGap: 36,
          splitLine: { show: true, lineStyle: { type: 'dashed', color: '#e5e7eb' } }
        },
        yAxis: {
          type: 'value',
          name: 'Channels',
          nameLocation: 'middle',
          nameGap: 50,
          min: 0,
          max: channelCount + 1,
          axisLabel: {
            formatter: value => {
              const rounded = Math.round(value)
              const idx = channelCount - rounded
              if (idx >= 0 && idx < channelCount && Math.abs(value - rounded) < 0.06) return channels[idx].name
              return ''
            },
            fontSize: 10
          },
          splitLine: { show: true, lineStyle: { type: 'dashed', color: '#e5e7eb' } }
        },
        series
      }, true)

      chart.resize()
    },

    renderPsdChart () {
      const chart = this.ensureMainChart()
      if (!chart || !this.eegPreview) return

      const x = this.eegPreview.frequencies || []
      const avg = this.eegPreview.average_psd || []
      const channelPsd = this.eegPreview.channel_psd || []

      const series = [
        {
          name: '平均 PSD',
          type: 'line',
          showSymbol: false,
          smooth: true,
          lineStyle: { width: 2.4 },
          data: x.map((freq, i) => [freq, avg[i]])
        }
      ]

      channelPsd.slice(0, 8).forEach(item => {
        series.push({
          name: item.name,
          type: 'line',
          showSymbol: false,
          smooth: true,
          lineStyle: { width: 1, opacity: 0.35 },
          data: x.map((freq, i) => [freq, item.values[i]])
        })
      })

      chart.setOption({
        animation: false,
        title: { text: 'Welch PSD', left: 'center', top: 0, textStyle: { fontSize: 16, fontWeight: 'bold' } },
        tooltip: { trigger: 'axis', confine: true },
        legend: { type: 'scroll', top: 30, left: 10, right: 10 },
        grid: { left: 64, right: 28, top: 82, bottom: 58 },
        xAxis: {
          type: 'value',
          name: 'Frequency (Hz)',
          nameLocation: 'middle',
          nameGap: 34,
          splitLine: { lineStyle: { type: 'dashed', color: '#e5e7eb' } }
        },
        yAxis: {
          type: 'value',
          name: 'dB/Hz',
          nameLocation: 'middle',
          nameGap: 48,
          splitLine: { lineStyle: { type: 'dashed', color: '#e5e7eb' } }
        },
        series
      }, true)

      chart.resize()
    },

    renderFeatureHeatmap () {
      const chart = this.ensureMainChart()
      if (!chart || !this.eegPreview) return

      const bands = this.eegPreview.bands || []
      const channels = this.eegPreview.channels || []
      const data = this.eegPreview.heatmap_data || []

      chart.setOption({
        animation: false,
        title: { text: 'Channel × Frequency Band Feature Map', left: 'center', top: 0, textStyle: { fontSize: 16, fontWeight: 'bold' } },
        tooltip: {
          position: 'top',
          formatter: params => {
            const band = bands[params.data[0]]
            const ch = channels[params.data[1]]
            return `${ch}<br/>${band}: ${Number(params.data[2]).toFixed(4)}`
          }
        },
        grid: { left: 74, right: 28, top: 70, bottom: 54 },
        xAxis: {
          type: 'category',
          data: bands,
          splitArea: { show: true }
        },
        yAxis: {
          type: 'category',
          data: channels,
          splitArea: { show: true },
          axisLabel: { fontSize: 9 }
        },
        visualMap: {
          min: this.eegPreview.value_min || 0,
          max: this.eegPreview.value_max || 1,
          calculable: true,
          orient: 'horizontal',
          left: 'center',
          bottom: 8
        },
        series: [{
          name: 'DE/de_LDS',
          type: 'heatmap',
          data,
          emphasis: {
            itemStyle: {
              shadowBlur: 8,
              shadowColor: 'rgba(0,0,0,0.25)'
            }
          }
        }]
      }, true)

      chart.resize()
    },

    renderBandSummary () {
      const chart = this.ensureMainChart()
      if (!chart || !this.eegPreview) return

      const bands = this.eegPreview.bands || []
      const values = this.eegPreview.band_values || []
      const std = this.eegPreview.band_std || []

      chart.setOption({
        animation: false,
        title: { text: 'Band Feature Summary', left: 'center', top: 0, textStyle: { fontSize: 16, fontWeight: 'bold' } },
        tooltip: { trigger: 'axis' },
        grid: { left: 58, right: 28, top: 70, bottom: 58 },
        xAxis: { type: 'category', data: bands },
        yAxis: { type: 'value', name: 'Mean |Feature|' },
        series: [
          {
            name: '均值',
            type: 'bar',
            barWidth: 38,
            data: values
          },
          {
            name: '标准差',
            type: 'line',
            smooth: true,
            data: std
          }
        ]
      }, true)

      chart.resize()
    },

    renderTrialTrend () {
      const chart = this.ensureMainChart()
      if (!chart || !this.eegPreview) return

      const bands = this.eegPreview.bands || []
      const trend = this.eegPreview.trial_trend || []
      const xData = trend.map(item => `T${item.trial}`)

      const series = bands.map((band, bandIndex) => ({
        name: band,
        type: 'line',
        smooth: true,
        data: trend.map(item => item.band_values ? item.band_values[bandIndex] : 0)
      }))

      chart.setOption({
        animation: false,
        title: { text: 'Trial / Segment Band Trend', left: 'center', top: 0, textStyle: { fontSize: 16, fontWeight: 'bold' } },
        tooltip: { trigger: 'axis' },
        legend: { top: 30 },
        grid: { left: 58, right: 28, top: 78, bottom: 58 },
        xAxis: { type: 'category', data: xData, name: 'Trial / Segment' },
        yAxis: { type: 'value', name: 'Mean |Feature|' },
        series
      }, true)

      chart.resize()
    },

    renderLabelDistributionMain () {
      const chart = this.ensureMainChart()
      if (!chart || !this.eegPreview) return

      const dist = this.eegPreview.label_distribution || {}
      const names = Object.keys(dist)
      const values = names.map(name => dist[name])

      chart.setOption({
        animation: false,
        title: { text: 'Label Distribution', left: 'center', top: 0, textStyle: { fontSize: 16, fontWeight: 'bold' } },
        tooltip: { trigger: 'item' },
        legend: { bottom: 8 },
        series: [{
          name: '标签数量',
          type: 'pie',
          radius: ['35%', '65%'],
          center: ['50%', '48%'],
          data: names.map((name, index) => ({ name, value: values[index] })),
          label: { formatter: '{b}: {c}' }
        }]
      }, true)

      chart.resize()
    },

    renderHeadChart () {
      const chart = this.ensureSideChart()
      if (!chart || !this.eegPreview) return

      const values = Array.isArray(this.eegPreview.topomap_values) ? this.eegPreview.topomap_values : []
      const channels = Array.isArray(this.eegPreview.channels) ? this.eegPreview.channels : []
      const maxVal = Math.max.apply(null, values.concat([1]))
      const points = this.buildHeadPoints(channels.length)

      const scatterData = channels.map((channel, index) => {
        const position = points[index] || { x: 0, y: 0 }
        return [Number(position.x || 0), Number(position.y || 0), values[index] || 0, channel.name]
      })

      const circle = []
      for (let i = 0; i <= 120; i++) {
        const theta = Math.PI * 2 * i / 120
        circle.push([Math.cos(theta), Math.sin(theta)])
      }

      chart.setOption({
        animation: false,
        tooltip: {
          formatter: params => {
            if (params.seriesType !== 'scatter') return ''
            const data = params.data
            return `${data[3]}<br/>平均绝对幅值：${Number(data[2]).toFixed(3)}`
          }
        },
        xAxis: { type: 'value', min: -1.35, max: 1.35, show: false },
        yAxis: { type: 'value', min: -1.35, max: 1.35, show: false },
        grid: { left: 0, right: 0, top: 0, bottom: 0 },
        series: [
          { name: 'head', type: 'line', data: circle, showSymbol: false, silent: true, lineStyle: { color: '#374151', width: 2 } },
          { name: 'nose', type: 'line', data: [[-0.16, -1.0], [0, -1.20], [0.16, -1.0]], showSymbol: false, silent: true, lineStyle: { color: '#374151', width: 2 } },
          {
            name: 'channels',
            type: 'scatter',
            data: scatterData,
            symbolSize: 9,
            itemStyle: {
              color: params => {
                const value = params.data[2] || 0
                const ratio = Math.max(0, Math.min(1, value / maxVal))
                const hue = 230 - 230 * ratio
                return `hsl(${hue}, 78%, 55%)`
              }
            },
            emphasis: { scale: 1.8 }
          }
        ]
      }, true)

      chart.resize()
    },

    renderPsdBandChart () {
      const chart = this.ensureSideChart()
      if (!chart || !this.eegPreview) return

      const power = this.eegPreview.band_power || {}
      const names = Object.keys(power)
      const values = names.map(name => power[name])

      chart.setOption({
        animation: false,
        tooltip: { trigger: 'axis' },
        grid: { left: 42, right: 16, top: 24, bottom: 36 },
        xAxis: { type: 'category', data: names, axisLabel: { rotate: 35 } },
        yAxis: { type: 'value', name: 'dB' },
        series: [{ name: '频带PSD', type: 'bar', data: values }]
      }, true)

      chart.resize()
    },

    renderBandMiniBar () {
      const chart = this.ensureSideChart()
      if (!chart || !this.eegPreview) return

      const bands = this.eegPreview.bands || []
      const values = this.eegPreview.band_summary || []

      chart.setOption({
        animation: false,
        tooltip: { trigger: 'axis' },
        grid: { left: 42, right: 16, top: 24, bottom: 36 },
        xAxis: { type: 'category', data: bands, axisLabel: { rotate: 35 } },
        yAxis: { type: 'value' },
        series: [{ name: '平均|特征|', type: 'bar', data: values }]
      }, true)

      chart.resize()
    },

    renderTopChannelsChart () {
      const chart = this.ensureSideChart()
      if (!chart || !this.eegPreview) return

      const top = this.eegPreview.top_channels || []
      chart.setOption({
        animation: false,
        tooltip: { trigger: 'axis' },
        grid: { left: 48, right: 18, top: 24, bottom: 56 },
        xAxis: { type: 'category', data: top.map(item => item.name), axisLabel: { rotate: 45 } },
        yAxis: { type: 'value' },
        series: [{ name: 'Top通道', type: 'bar', data: top.map(item => item.value) }]
      }, true)

      chart.resize()
    },

    renderTrialLabelChart () {
      const chart = this.ensureSideChart()
      if (!chart || !this.eegPreview) return
      return this.renderLabelDistributionSide()
    },

    renderLabelDistributionSide () {
      const chart = this.ensureSideChart()
      if (!chart || !this.eegPreview) return

      const dist = this.eegPreview.label_distribution || {}
      const names = Object.keys(dist)
      const values = names.map(name => dist[name])

      if (!names.length) {
        chart.setOption({
          title: { text: '无标签', left: 'center', top: 'middle', textStyle: { color: '#909399', fontSize: 14 } },
          xAxis: { show: false },
          yAxis: { show: false },
          series: []
        }, true)
        chart.resize()
        return
      }

      chart.setOption({
        animation: false,
        tooltip: { trigger: 'axis' },
        grid: { left: 42, right: 16, top: 24, bottom: 36 },
        xAxis: { type: 'category', data: names },
        yAxis: { type: 'value' },
        series: [{ name: '标签数量', type: 'bar', data: values }]
      }, true)

      chart.resize()
    },

    buildHeadPoints (count) {
      const rows = [
        { y: -0.82, half: 0.38, n: 5 },
        { y: -0.62, half: 0.58, n: 7 },
        { y: -0.40, half: 0.74, n: 9 },
        { y: -0.16, half: 0.84, n: 10 },
        { y: 0.08, half: 0.86, n: 10 },
        { y: 0.32, half: 0.76, n: 9 },
        { y: 0.56, half: 0.60, n: 7 },
        { y: 0.78, half: 0.42, n: 5 }
      ]

      const points = []
      rows.forEach(row => {
        for (let i = 0; i < row.n; i++) {
          const x = row.n === 1 ? 0 : -row.half + i * (row.half * 2 / (row.n - 1))
          if (x * x + row.y * row.y <= 0.96) points.push({ x, y: row.y })
        }
      })

      while (points.length < count) points.push({ x: 0, y: 0 })
      return points.slice(0, count)
    }
  }
}
</script>

<style scoped>
.page-card {
  margin-top: 18px;
  border-radius: 14px;
}

.eeg-uploader {
  margin-top: 8px;
}

.upload-actions {
  margin-top: 18px;
}

.page-toolbar,
.preview-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.dataset-select {
  width: 460px;
}

.visual-select {
  width: 220px;
}

.small-select {
  width: 160px;
}

.dataset-option {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.card-header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.card-title {
  font-size: 16px;
  font-weight: 700;
  color: #1f2937;
}

.card-subtitle {
  margin-top: 4px;
  font-size: 12px;
  color: #8a94a6;
  line-height: 1.5;
}

.preview-alert {
  margin-top: 14px;
}

.preview-layout {
  margin-top: 16px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 305px;
  gap: 18px;
  align-items: stretch;
}

.wave-panel,
.head-panel {
  border: 1px solid #e5e7eb;
  border-radius: 14px;
  background: #fbfdff;
  padding: 16px;
}

.preview-title-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
  margin-bottom: 10px;
}

.preview-main-title {
  font-size: 15px;
  font-weight: 700;
  color: #1f2937;
}

.preview-sub-title {
  margin-top: 4px;
  font-size: 12px;
  color: #8a94a6;
  line-height: 1.5;
}

.tag-group {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.eeg-chart {
  width: 100%;
  height: 520px;
  border-radius: 10px;
  background: #ffffff;
}

.axis-tip {
  margin-top: 8px;
  font-size: 12px;
  color: #8a94a6;
  line-height: 1.6;
}

.head-panel {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.head-chart {
  width: 270px;
  height: 270px;
  margin-top: 8px;
}

.meta-list {
  width: 100%;
  margin-top: 8px;
}

.meta-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 9px 0;
  border-bottom: 1px dashed #e5e7eb;
  font-size: 13px;
}

.meta-item span {
  color: #8a94a6;
}

.meta-item b {
  color: #1f2937;
  max-width: 175px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.loading-text {
  padding: 18px;
  color: #8a94a6;
  text-align: center;
}

@media (max-width: 1200px) {
  .preview-layout {
    grid-template-columns: 1fr;
  }

  .head-panel {
    align-items: flex-start;
  }

  .dataset-select,
  .visual-select {
    width: 100%;
  }
}
</style>
