<template>
  <div class="dashboard-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item>首页</el-breadcrumb-item>
      <el-breadcrumb-item>系统概览</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card hero-card">
      <div class="hero-content">
        <div class="hero-main">
          <div class="hero-label">EEG Emotion Music Platform</div>
          <h2 class="page-title">脑电情绪识别与音乐干预推荐平台</h2>
          <p class="page-subtitle">
            系统支持 EEG 数据接入、质量评估、DE 特征提取、LA-CTMixer 情绪识别、
            歌曲特征分析和基于情绪状态的音乐干预推荐。
          </p>
        </div>

        <div class="hero-status">
          <div class="status-item">
            <span>最新质控分</span>
            <b>{{ latestQualityScore }}</b>
          </div>
          <div class="status-item">
            <span>最新情绪</span>
            <b>{{ latestEmotionLabel }}</b>
          </div>
        </div>
      </div>

      <div class="metric-grid overview-grid">
        <div class="metric-box" v-for="item in metrics" :key="item.label">
          <div class="metric-icon" :class="item.className">
            <i :class="item.icon"></i>
          </div>
          <div class="metric-content">
            <div class="metric-label">{{ item.label }}</div>
            <div class="metric-value">{{ item.value }}</div>
            <div class="metric-desc">{{ item.desc }}</div>
          </div>
        </div>
      </div>
    </el-card>

    <el-row :gutter="18" class="chart-row">
      <el-col :span="14">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">近 14 天 EEG 上传趋势</div>
              <div class="chart-subtitle">按 EEGDataset.created_at 统计每日上传数量</div>
            </div>
            <el-tag size="mini" type="primary">Trend</el-tag>
          </div>
          <div ref="uploadTrendChart" class="chart large-chart"></div>
        </el-card>
      </el-col>

      <el-col :span="10">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">数据类型分布</div>
              <div class="chart-subtitle">原始波形 / 科研验证数据 / 模型验证数据</div>
            </div>
            <el-tag size="mini" type="success">Dataset</el-tag>
          </div>
          <div ref="datasetTypeChart" class="chart large-chart"></div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="18" class="chart-row">
      <el-col :span="12">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">数据处理状态分布</div>
              <div class="chart-subtitle">展示 uploaded / quality_checked / featured / inferred 等状态</div>
            </div>
            <el-tag size="mini" type="warning">Pipeline</el-tag>
          </div>
          <div ref="statusChart" class="chart"></div>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">信号质量评分分布</div>
              <div class="chart-subtitle">按 QualityReport.score 分桶统计</div>
            </div>
            <el-tag size="mini" type="danger">Quality</el-tag>
          </div>
          <div ref="qualityChart" class="chart"></div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="18" class="chart-row">
      <el-col :span="10">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">情绪识别结果分布</div>
              <div class="chart-subtitle">统计消极 / 中性 / 积极等识别结果</div>
            </div>
            <el-tag size="mini" type="primary">Emotion</el-tag>
          </div>
          <div ref="emotionChart" class="chart"></div>
        </el-card>
      </el-col>

      <el-col :span="14">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">Valence - Arousal 情绪空间</div>
              <div class="chart-subtitle">每个点代表一条情绪识别记录</div>
            </div>
            <el-tag size="mini" type="success">VA Space</el-tag>
          </div>
          <div ref="vaChart" class="chart"></div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="18" class="chart-row">
      <el-col :span="12">
        <el-card class="chart-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">音乐资源类别分布</div>
              <div class="chart-subtitle">统计音乐库中不同干预类别的歌曲数量</div>
            </div>
            <el-tag size="mini" type="info">Music</el-tag>
          </div>
          <div ref="musicChart" class="chart"></div>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card class="chart-card process-card">
          <div slot="header" class="chart-header">
            <div>
              <div class="chart-title">系统流程</div>
              <div class="chart-subtitle">从 EEG 数据到音乐干预的完整处理链路</div>
            </div>
            <el-tag size="mini">Workflow</el-tag>
          </div>

          <el-steps :active="5" finish-status="success" align-center>
            <el-step title="数据接入" description="上传 EEG 数据"></el-step>
            <el-step title="质量评估" description="信号/特征质控"></el-step>
            <el-step title="特征提取" description="生成模型输入"></el-step>
            <el-step title="情绪识别" description="加载 LA-CTMixer"></el-step>
            <el-step title="音乐推荐" description="生成干预歌单"></el-step>
          </el-steps>

          <div class="workflow-tip">
            首页图表会随着数据上传、质控、识别和音乐推荐记录自动更新。
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script>
import * as echarts from 'echarts'

export default {
  name: 'HomeWelcom',

  data () {
    return {
      summary: {},
      charts: []
    }
  },

  computed: {
    chartData () {
      return this.summary.charts || {}
    },

    latestQualityScore () {
      const value = this.pick(['latest_quality_score'], null)
      return value === null || value === undefined ? '暂无' : Number(value).toFixed(1)
    },

    latestEmotionLabel () {
      return this.pick(['latest_emotion_label'], '暂无')
    },

    metrics () {
      return [
        { label: 'EEG 数据集', value: this.pick(['dataset_count', 'datasets', 'eeg_dataset_count'], 0), desc: '已上传数据总量', icon: 'el-icon-data-line', className: 'icon-blue' },
        { label: '质控报告', value: this.pick(['quality_count'], 0), desc: '质量评估记录', icon: 'el-icon-finished', className: 'icon-green' },
        { label: '情绪识别记录', value: this.pick(['emotion_count', 'emotion_result_count', 'emotion_results'], 0), desc: '模型推理结果', icon: 'el-icon-magic-stick', className: 'icon-purple' },
        { label: '音乐资源', value: this.pick(['music_count', 'music_track_count', 'tracks'], 0), desc: '可推荐歌曲数', icon: 'el-icon-headset', className: 'icon-orange' },
        { label: '干预推荐记录', value: this.pick(['intervention_count', 'recommendation_count'], 0), desc: '干预闭环记录', icon: 'el-icon-guide', className: 'icon-red' },
        { label: '报告数量', value: this.pick(['report_count'], 0), desc: '分析报告归档', icon: 'el-icon-document', className: 'icon-cyan' }
      ]
    }
  },

  created () {
    this.loadSummary()
  },

  mounted () {
    window.addEventListener('resize', this.resizeCharts)
  },

  beforeDestroy () {
    window.removeEventListener('resize', this.resizeCharts)
    this.disposeCharts()
  },

  methods: {
    pick (keys, defaultValue) {
      for (const key of keys) {
        if (this.summary[key] !== undefined && this.summary[key] !== null) return this.summary[key]
      }
      return defaultValue
    },

    async loadSummary () {
      try {
        const resp = await this.$http.get('/dashboard/summary')
        this.summary = this.$unwrap(resp) || {}
      } catch (e) {
        this.summary = {}
        if (this.$msg && this.$msg.error) this.$msg.error('首页统计数据加载失败')
      }

      this.$nextTick(() => {
        this.renderCharts()
      })
    },

    disposeCharts () {
      this.charts.forEach(chart => {
        if (chart && chart.dispose) chart.dispose()
      })
      this.charts = []
    },

    resizeCharts () {
      this.charts.forEach(chart => {
        if (chart && chart.resize) chart.resize()
      })
    },

    initChart (refName) {
      const dom = this.$refs[refName]
      if (!dom) return null
      const chart = echarts.init(dom)
      this.charts.push(chart)
      return chart
    },

    renderCharts () {
      this.disposeCharts()
      this.renderUploadTrend()
      this.renderDatasetType()
      this.renderStatus()
      this.renderQuality()
      this.renderEmotion()
      this.renderVA()
      this.renderMusic()
      this.resizeCharts()
    },

    emptyOption (title) {
      return {
        title: {
          text: title || '暂无数据',
          left: 'center',
          top: 'middle',
          textStyle: { color: '#94a3b8', fontSize: 14, fontWeight: 'normal' }
        }
      }
    },

    renderUploadTrend () {
      const chart = this.initChart('uploadTrendChart')
      if (!chart) return

      const data = this.chartData.upload_trend || {}
      const dates = data.dates || []
      const counts = data.counts || []

      if (!dates.length) {
        chart.setOption(this.emptyOption('暂无上传趋势数据'))
        return
      }

      chart.setOption({
        color: ['#409eff'],
        tooltip: { trigger: 'axis' },
        grid: { left: 42, right: 24, top: 38, bottom: 42 },
        xAxis: {
          type: 'category',
          boundaryGap: false,
          data: dates,
          axisLabel: { color: '#64748b' },
          axisLine: { lineStyle: { color: '#dbe4f0' } }
        },
        yAxis: {
          type: 'value',
          minInterval: 1,
          axisLabel: { color: '#64748b' },
          splitLine: { lineStyle: { color: '#eef2f7' } }
        },
        series: [{
          name: '上传数量',
          type: 'line',
          smooth: true,
          symbolSize: 7,
          areaStyle: { opacity: 0.18 },
          lineStyle: { width: 3 },
          data: counts
        }]
      })
    },

    renderDatasetType () {
      const chart = this.initChart('datasetTypeChart')
      if (!chart) return

      const data = this.chartData.dataset_type_distribution || []

      if (!data.length) {
        chart.setOption(this.emptyOption('暂无数据类型统计'))
        return
      }

      chart.setOption({
        color: ['#409eff', '#67c23a', '#e6a23c', '#909399'],
        tooltip: { trigger: 'item' },
        legend: { bottom: 0, left: 'center' },
        series: [{
          name: '数据类型',
          type: 'pie',
          radius: ['48%', '72%'],
          center: ['50%', '45%'],
          avoidLabelOverlap: true,
          label: { formatter: '{b}\\n{c} 条' },
          data
        }]
      })
    },

    renderStatus () {
      const chart = this.initChart('statusChart')
      if (!chart) return

      const data = this.chartData.status_distribution || []

      if (!data.length) {
        chart.setOption(this.emptyOption('暂无处理状态统计'))
        return
      }

      chart.setOption({
        color: ['#67c23a'],
        tooltip: { trigger: 'axis' },
        grid: { left: 86, right: 24, top: 28, bottom: 32 },
        xAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: '#eef2f7' } }
        },
        yAxis: {
          type: 'category',
          data: data.map(item => item.name),
          axisLabel: { color: '#64748b' }
        },
        series: [{
          name: '数量',
          type: 'bar',
          barWidth: 18,
          data: data.map(item => item.value)
        }]
      })
    },

    renderQuality () {
      const chart = this.initChart('qualityChart')
      if (!chart) return

      const quality = this.chartData.quality_score_distribution || {}
      const buckets = quality.buckets || []

      if (!buckets.length) {
        chart.setOption(this.emptyOption('暂无质量评分数据'))
        return
      }

      chart.setOption({
        color: ['#e6a23c'],
        tooltip: { trigger: 'axis' },
        grid: { left: 42, right: 24, top: 42, bottom: 38 },
        title: {
          text: quality.avg_score === null || quality.avg_score === undefined ? '' : `平均分 ${Number(quality.avg_score).toFixed(1)}`,
          right: 12,
          top: 0,
          textStyle: { color: '#1f2937', fontSize: 13 }
        },
        xAxis: {
          type: 'category',
          data: buckets.map(item => item.name),
          axisLabel: { color: '#64748b' }
        },
        yAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: '#eef2f7' } }
        },
        series: [{
          name: '质控报告数',
          type: 'bar',
          barWidth: 32,
          data: buckets.map(item => item.value)
        }]
      })
    },

    renderEmotion () {
      const chart = this.initChart('emotionChart')
      if (!chart) return

      const data = this.chartData.emotion_distribution || []

      if (!data.length) {
        chart.setOption(this.emptyOption('暂无情绪识别数据'))
        return
      }

      chart.setOption({
        color: ['#f56c6c', '#409eff', '#67c23a', '#909399'],
        tooltip: { trigger: 'item' },
        legend: { bottom: 0, left: 'center' },
        series: [{
          name: '情绪类别',
          type: 'pie',
          radius: ['42%', '68%'],
          center: ['50%', '44%'],
          label: { formatter: '{b}\\n{d}%' },
          data
        }]
      })
    },

    renderVA () {
      const chart = this.initChart('vaChart')
      if (!chart) return

      const points = this.chartData.valence_arousal_points || []

      if (!points.length) {
        chart.setOption(this.emptyOption('暂无 Valence-Arousal 数据'))
        return
      }

      chart.setOption({
        color: ['#7c3aed'],
        tooltip: {
          trigger: 'item',
          formatter: params => {
            const item = params.data.raw || {}
            return [
              `情绪：${item.label || '未知'}`,
              `Valence：${item.valence}`,
              `Arousal：${item.arousal}`,
              item.confidence !== null && item.confidence !== undefined ? `置信度：${item.confidence}` : '',
              item.dataset_id ? `数据ID：${item.dataset_id}` : ''
            ].filter(Boolean).join('<br/>')
          }
        },
        grid: { left: 52, right: 28, top: 28, bottom: 48 },
        xAxis: {
          type: 'value',
          min: 0,
          max: 1,
          name: 'Valence',
          nameLocation: 'middle',
          nameGap: 32,
          splitLine: { lineStyle: { color: '#eef2f7' } }
        },
        yAxis: {
          type: 'value',
          min: 0,
          max: 1,
          name: 'Arousal',
          nameLocation: 'middle',
          nameGap: 36,
          splitLine: { lineStyle: { color: '#eef2f7' } }
        },
        series: [{
          name: '情绪点',
          type: 'scatter',
          symbolSize: value => {
            const confidence = value[2] || 0.6
            return 10 + confidence * 12
          },
          data: points.map(item => ({
            value: [item.valence, item.arousal, item.confidence || 0.6],
            raw: item
          }))
        }]
      })
    },

    renderMusic () {
      const chart = this.initChart('musicChart')
      if (!chart) return

      const data = this.chartData.music_category_distribution || []

      if (!data.length) {
        chart.setOption(this.emptyOption('暂无音乐类别数据'))
        return
      }

      chart.setOption({
        color: ['#14b8a6'],
        tooltip: { trigger: 'axis' },
        grid: { left: 56, right: 24, top: 28, bottom: 80 },
        xAxis: {
          type: 'category',
          data: data.map(item => item.name),
          axisLabel: { rotate: 30, color: '#64748b' }
        },
        yAxis: {
          type: 'value',
          minInterval: 1,
          splitLine: { lineStyle: { color: '#eef2f7' } }
        },
        series: [{
          name: '歌曲数',
          type: 'bar',
          barWidth: 24,
          data: data.map(item => item.value)
        }]
      })
    }
  }
}
</script>

<style scoped>
.dashboard-page {
  width: 100%;
}

.page-card {
  margin-top: 18px;
  border-radius: 16px;
}

.hero-card {
  overflow: hidden;
  background:
    radial-gradient(circle at 15% 20%, rgba(64, 158, 255, 0.18), transparent 30%),
    radial-gradient(circle at 90% 12%, rgba(103, 194, 58, 0.16), transparent 28%),
    linear-gradient(135deg, #ffffff, #eef6ff);
  border: 1px solid #e6f0ff;
}

.hero-content {
  display: flex;
  justify-content: space-between;
  gap: 20px;
  align-items: flex-start;
}

.hero-main {
  min-width: 0;
}

.hero-label {
  display: inline-block;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(64, 158, 255, 0.12);
  color: #2563eb;
  font-size: 12px;
  font-weight: 700;
}

.page-title {
  margin: 12px 0 8px;
  color: #1f2937;
  font-size: 26px;
  font-weight: 800;
}

.page-subtitle {
  max-width: 860px;
  color: #64748b;
  line-height: 1.8;
  margin: 0;
}

.hero-status {
  display: flex;
  gap: 12px;
  flex-shrink: 0;
}

.status-item {
  min-width: 118px;
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(226, 232, 240, 0.9);
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
}

.status-item span {
  display: block;
  color: #64748b;
  font-size: 12px;
}

.status-item b {
  display: block;
  margin-top: 7px;
  color: #111827;
  font-size: 22px;
}

.overview-grid {
  margin-top: 24px;
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 14px;
}

.metric-box {
  min-height: 104px;
  padding: 16px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.86);
  border: 1px solid #e5edf8;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.06);
  display: flex;
  gap: 12px;
  align-items: center;
}

.metric-icon {
  width: 42px;
  height: 42px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  font-size: 20px;
  flex-shrink: 0;
}

.icon-blue { background: linear-gradient(135deg, #409eff, #2563eb); }
.icon-green { background: linear-gradient(135deg, #67c23a, #16a34a); }
.icon-purple { background: linear-gradient(135deg, #8b5cf6, #6d28d9); }
.icon-orange { background: linear-gradient(135deg, #e6a23c, #f97316); }
.icon-red { background: linear-gradient(135deg, #f56c6c, #dc2626); }
.icon-cyan { background: linear-gradient(135deg, #14b8a6, #0891b2); }

.metric-label {
  color: #64748b;
  font-size: 12px;
}

.metric-value {
  margin-top: 4px;
  color: #111827;
  font-size: 25px;
  font-weight: 800;
}

.metric-desc {
  margin-top: 2px;
  color: #94a3b8;
  font-size: 11px;
}

.chart-row {
  margin-top: 18px;
}

.chart-card {
  border-radius: 16px;
  height: 100%;
}

.chart-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.chart-title {
  color: #1f2937;
  font-size: 15px;
  font-weight: 700;
}

.chart-subtitle {
  margin-top: 4px;
  color: #94a3b8;
  font-size: 12px;
}

.chart {
  width: 100%;
  height: 330px;
}

.large-chart {
  height: 360px;
}

.process-card {
  min-height: 420px;
}

.workflow-tip {
  margin-top: 36px;
  padding: 14px 16px;
  border-radius: 12px;
  background: #f8fafc;
  color: #64748b;
  font-size: 13px;
  line-height: 1.7;
}

@media (max-width: 1400px) {
  .overview-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .hero-content {
    flex-direction: column;
  }

  .hero-status {
    width: 100%;
  }

  .status-item {
    flex: 1;
  }

  .overview-grid {
    grid-template-columns: repeat(1, minmax(0, 1fr));
  }
}
</style>
