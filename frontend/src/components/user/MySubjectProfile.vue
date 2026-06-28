<template>
  <div class="my-subject-profile-page">
    <el-breadcrumb separator-class="el-icon-arrow-right">
      <el-breadcrumb-item :to="{ path: '/home' }">首页</el-breadcrumb-item>
      <el-breadcrumb-item>个人记录</el-breadcrumb-item>
      <el-breadcrumb-item>我的被试档案</el-breadcrumb-item>
    </el-breadcrumb>

    <el-card class="page-card" v-loading="loading">
      <div slot="header" class="card-header-row">
        <span>我的被试档案</span>
        <el-button icon="el-icon-refresh" size="mini" @click="loadProfile">刷新</el-button>
      </div>

      <el-alert
        title="普通用户注册或首次上传 EEG 数据后，系统会自动生成个人被试档案。该档案用于把个人 EEG 数据、质量检测、情绪识别、音乐推荐和报告串起来。"
        type="info"
        show-icon
        :closable="false"
        class="profile-alert"
      />

      <el-descriptions v-if="profile" :column="2" border>
        <el-descriptions-item label="全局被试编号">{{ profile.subject_code || '-' }}</el-descriptions-item>
        <el-descriptions-item label="绑定用户">{{ profile.bind_username || '-' }}</el-descriptions-item>
        <el-descriptions-item label="姓名/代号">{{ profile.name || '-' }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ profile.status || '-' }}</el-descriptions-item>
        <el-descriptions-item label="性别">{{ profile.gender || '-' }}</el-descriptions-item>
        <el-descriptions-item label="年龄">{{ profile.age || '-' }}</el-descriptions-item>
        <el-descriptions-item label="参与项目" :span="2">{{ profile.project_names || '暂未加入科研项目' }}</el-descriptions-item>
        <el-descriptions-item label="备注" :span="2">{{ profile.notes || '-' }}</el-descriptions-item>
        <el-descriptions-item label="创建时间" :span="2">{{ profile.created_at || '-' }}</el-descriptions-item>
      </el-descriptions>

      <el-empty v-else-if="!loading" description="暂无个人被试档案"></el-empty>
    </el-card>
  </div>
</template>

<script>
export default {
  name: 'MySubjectProfile',

  data () {
    return {
      profile: null,
      loading: false
    }
  },

  created () {
    this.loadProfile()
  },

  methods: {
    async loadProfile () {
      this.loading = true
      try {
        const resp = await this.$http.get('/research/subjects/self')
        const data = this.$unwrap(resp)
        this.profile = data || null
      } catch (e) {
        this.$msg.error(this.pickErrorMessage(e) || '个人被试档案加载失败')
      } finally {
        this.loading = false
      }
    },

    pickErrorMessage (e) {
      if (!e || !e.response || !e.response.data) return ''
      const data = e.response.data
      return data.message || data.msg || data.error || ''
    }
  }
}
</script>

<style scoped>
.my-subject-profile-page {
  width: 100%;
}

.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.profile-alert {
  margin-bottom: 16px;
}
</style>
