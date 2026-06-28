<template>
  <div class="animated-login-page" @mousemove="handleMouseMove">
    <!-- 左侧动画品牌区 -->
    <section class="login-visual-panel">
      <div class="brand-block">
        <div class="brand-mark">
          <span class="brand-mark-dot"></span>
          <span class="brand-mark-text">EEG</span>
          <span class="brand-mark-wave"></span>
        </div>
        <div>
          <div class="brand-title">脑电音乐治疗</div>
          <div class="brand-subtitle">Emotion Music Platform</div>
        </div>
      </div>

      <div class="visual-copy">
        <h1>基于 EEG 情绪识别的音乐干预推荐系统</h1>
        <p>
          支持脑电数据上传、质量评价、情绪识别、音乐推荐、项目授权和科研反馈闭环。
        </p>
      </div>

      <div class="character-stage">
        <!-- 紫色角色：输入密码时双手准确覆盖眼睛 -->
        <div
          ref="purple"
          class="character purple-character"
          :class="{ 'password-cover': isPasswordCovering, 'peek-mode': isPasswordPeeking }"
          :style="characterStyle('purple')"
        >
          <div class="face face-purple" :style="faceStyle('purple')">
            <div class="eye-ball" :class="{ blinking: purpleBlinking }">
              <span class="pupil" :style="pupilStyle('purple', 'left')"></span>
            </div>
            <div class="eye-ball" :class="{ blinking: purpleBlinking }">
              <span class="pupil" :style="pupilStyle('purple', 'right')"></span>
            </div>
          </div>
          <div class="cover-palm purple-palm-left"></div>
          <div class="cover-palm purple-palm-right"></div>
        </div>

        <!-- 黑色角色 -->
        <div
          ref="black"
          class="character black-character"
          :class="{ 'password-cover': isPasswordCovering, 'peek-mode': isPasswordPeeking }"
          :style="characterStyle('black')"
        >
          <div class="face face-black" :style="faceStyle('black')">
            <div class="eye-ball small-eye" :class="{ blinking: blackBlinking }">
              <span class="pupil small-pupil" :style="pupilStyle('black', 'left')"></span>
            </div>
            <div class="eye-ball small-eye" :class="{ blinking: blackBlinking }">
              <span class="pupil small-pupil" :style="pupilStyle('black', 'right')"></span>
            </div>
          </div>
          <div class="cover-palm black-palm-left"></div>
          <div class="cover-palm black-palm-right"></div>
        </div>

        <!-- 橙色角色 -->
        <div
          ref="orange"
          class="character orange-character"
          :class="{ 'password-cover': isPasswordCovering }"
          :style="characterStyle('orange')"
        >
          <div class="dot-face" :style="faceStyle('orange')">
            <span class="dot-eye" :style="pupilStyle('orange', 'left')"></span>
            <span class="dot-eye" :style="pupilStyle('orange', 'right')"></span>
          </div>
          <div class="cover-palm orange-palm-left"></div>
          <div class="cover-palm orange-palm-right"></div>
        </div>

        <!-- 黄色角色 -->
        <div
          ref="yellow"
          class="character yellow-character"
          :class="{ 'password-cover': isPasswordCovering }"
          :style="characterStyle('yellow')"
        >
          <div class="dot-face" :style="faceStyle('yellow')">
            <span class="dot-eye" :style="pupilStyle('yellow', 'left')"></span>
            <span class="dot-eye" :style="pupilStyle('yellow', 'right')"></span>
            <span class="mouth"></span>
          </div>
          <div class="cover-palm yellow-palm-left"></div>
          <div class="cover-palm yellow-palm-right"></div>
        </div>
      </div>

    </section>

    <!-- 右侧登录/注册区：按参考页做黑白极简风格 -->
    <section class="login-form-panel">
      <div class="mobile-brand">
        <div class="brand-mark light">
          <span class="brand-mark-dot"></span>
          <span class="brand-mark-text">EEG</span>
          <span class="brand-mark-wave"></span>
        </div>
        <div>
          <div class="brand-title dark-title">脑电音乐治疗</div>
          <div class="brand-subtitle dark-subtitle">Emotion Music Platform</div>
        </div>
      </div>

      <div class="form-card">
        <div class="form-header">
          <h2>{{ isLoginMode ? '欢迎回来' : '创建账号' }}</h2>
          <p>
            {{ isLoginMode ? '请输入账号信息进入平台' : '注册后默认成为普通用户，可管理个人 EEG 数据并参与科研项目' }}
          </p>
        </div>

        <el-alert
          v-if="errorText"
          :title="errorText"
          type="error"
          show-icon
          :closable="false"
          class="form-alert"
        ></el-alert>

        <el-form
          v-if="isLoginMode"
          ref="loginFormRef"
          :model="loginForm"
          :rules="loginRules"
          label-position="top"
          @submit.native.prevent
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model.trim="loginForm.username"
              placeholder="请输入用户名"
              autocomplete="off"
              @focus="focusField = 'username'"
              @blur="focusField = ''"
              @keyup.enter.native="handleLogin"
            ></el-input>
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input
              v-model="loginForm.password"
              :type="showLoginPassword ? 'text' : 'password'"
              placeholder="请输入密码"
              autocomplete="off"
              @focus="focusField = 'password'"
              @blur="focusField = ''"
              @keyup.enter.native="handleLogin"
            >
              <i
                slot="suffix"
                class="password-eye"
                :class="showLoginPassword ? 'el-icon-view' : 'el-icon-lock'"
                @mousedown.prevent
                @click="showLoginPassword = !showLoginPassword"
              ></i>
            </el-input>
          </el-form-item>

          <div class="form-options">
            <el-checkbox v-model="rememberMe">记住登录状态</el-checkbox>
            <span class="soft-link" @click="showForgetTip">忘记密码？</span>
          </div>

          <el-button
            class="main-button"
            :loading="loading"
            @click="handleLogin"
          >
            登录系统
          </el-button>
        </el-form>

        <el-form
          v-else
          ref="registerFormRef"
          :model="registerForm"
          :rules="registerRules"
          label-position="top"
          @submit.native.prevent
        >
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model.trim="registerForm.username"
              placeholder="请输入用户名"
              autocomplete="off"
              @focus="focusField = 'username'"
              @blur="focusField = ''"
              @keyup.enter.native="handleRegister"
            ></el-input>
          </el-form-item>

          <el-form-item label="密码" prop="password">
            <el-input
              v-model="registerForm.password"
              :type="showRegisterPassword ? 'text' : 'password'"
              placeholder="请输入密码"
              autocomplete="off"
              @focus="focusField = 'password'"
              @blur="focusField = ''"
              @keyup.enter.native="handleRegister"
            >
              <i
                slot="suffix"
                class="password-eye"
                :class="showRegisterPassword ? 'el-icon-view' : 'el-icon-lock'"
                @mousedown.prevent
                @click="showRegisterPassword = !showRegisterPassword"
              ></i>
            </el-input>
          </el-form-item>

          <el-form-item label="确认密码" prop="confirm_password">
            <el-input
              v-model="registerForm.confirm_password"
              :type="showRegisterPassword ? 'text' : 'password'"
              placeholder="请再次输入密码"
              autocomplete="off"
              @focus="focusField = 'password'"
              @blur="focusField = ''"
              @keyup.enter.native="handleRegister"
            ></el-input>
          </el-form-item>

          <el-button
            class="main-button"
            :loading="loading"
            @click="handleRegister"
          >
            注册普通用户
          </el-button>
        </el-form>

        <div class="mode-switch">
          <span>{{ isLoginMode ? '还没有账号？' : '已有账号？' }}</span>
          <button type="button" class="switch-button" @click="switchMode">
            {{ isLoginMode ? '立即注册' : '返回登录' }}
          </button>
        </div>

        <div class="project-note">
          登录后系统会按照普通用户、科研人员、管理员三类角色动态加载功能菜单。
        </div>
      </div>
    </section>
  </div>
</template>

<script>
export default {
  name: 'Login',

  data () {
    const validateConfirmPassword = (rule, value, callback) => {
      if (!value) {
        callback(new Error('请再次输入密码'))
        return
      }
      if (value !== this.registerForm.password) {
        callback(new Error('两次输入的密码不一致'))
        return
      }
      callback()
    }

    return {
      mode: 'login',
      loading: false,
      errorText: '',
      rememberMe: true,
      showLoginPassword: false,
      showRegisterPassword: false,
      focusField: '',
      mouseX: 0,
      mouseY: 0,
      purpleBlinking: false,
      blackBlinking: false,
      blinkTimers: [],
      loginForm: {
        username: '',
        password: ''
      },
      registerForm: {
        username: '',
        password: '',
        confirm_password: ''
      },
      loginRules: {
        username: [
          { required: true, message: '请输入用户名', trigger: 'blur' }
        ],
        password: [
          { required: true, message: '请输入密码', trigger: 'blur' }
        ]
      },
      registerRules: {
        username: [
          { required: true, message: '请输入用户名', trigger: 'blur' },
          { min: 2, max: 32, message: '用户名长度建议为 2 到 32 个字符', trigger: 'blur' }
        ],
        password: [
          { required: true, message: '请输入密码', trigger: 'blur' },
          { min: 3, message: '密码长度不能少于 3 位', trigger: 'blur' }
        ],
        confirm_password: [
          { validator: validateConfirmPassword, trigger: 'blur' }
        ]
      }
    }
  },

  computed: {
    isLoginMode () {
      return this.mode === 'login'
    },

    currentPassword () {
      return this.isLoginMode ? this.loginForm.password : this.registerForm.password
    },

    currentPasswordVisible () {
      return this.isLoginMode ? this.showLoginPassword : this.showRegisterPassword
    },

    isPasswordCovering () {
      return this.focusField === 'password' && !this.currentPasswordVisible
    },

    isPasswordPeeking () {
      return this.focusField === 'password' && this.currentPasswordVisible && !!this.currentPassword
    }
  },

  mounted () {
    window.addEventListener('mousemove', this.handleMouseMove)
    this.startBlinking('purple')
    this.startBlinking('black')
  },

  beforeDestroy () {
    window.removeEventListener('mousemove', this.handleMouseMove)
    this.blinkTimers.forEach(timer => clearTimeout(timer))
    this.blinkTimers = []
  },

  methods: {
    handleMouseMove (e) {
      this.mouseX = e.clientX
      this.mouseY = e.clientY
    },

    startBlinking (name) {
      const schedule = () => {
        const timer = setTimeout(() => {
          if (name === 'purple') this.purpleBlinking = true
          if (name === 'black') this.blackBlinking = true

          const closeTimer = setTimeout(() => {
            if (name === 'purple') this.purpleBlinking = false
            if (name === 'black') this.blackBlinking = false
            schedule()
          }, 150)

          this.blinkTimers.push(closeTimer)
        }, 3000 + Math.random() * 3500)

        this.blinkTimers.push(timer)
      }

      schedule()
    },

    getRefCenter (refName) {
      const el = this.$refs[refName]
      if (!el || !el.getBoundingClientRect) {
        return { x: window.innerWidth / 2, y: window.innerHeight / 2 }
      }

      const rect = el.getBoundingClientRect()
      return {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 3
      }
    },

    getCharacterPosition (refName) {
      const center = this.getRefCenter(refName)
      const dx = this.mouseX - center.x
      const dy = this.mouseY - center.y

      let faceX = this.limit(dx / 22, -15, 15)
      let faceY = this.limit(dy / 32, -10, 10)
      let skew = this.limit(-dx / 140, -7, 7)

      if (this.focusField === 'username') {
        faceX = 8
        faceY = -4
      }

      if (this.isPasswordCovering) {
        faceX = 0
        faceY = -2
        if (refName === 'purple') skew = -7
        if (refName === 'black') skew = 5
      }

      if (this.isPasswordPeeking) {
        faceX = 5
        faceY = 4
        skew = 0
      }

      return { faceX, faceY, skew }
    },

    characterStyle (refName) {
      const pos = this.getCharacterPosition(refName)
      const extra = {
        transform: `skewX(${pos.skew}deg)`
      }

      if (refName === 'purple' && this.isPasswordCovering) {
        extra.height = '430px'
        extra.transform = `skewX(${pos.skew}deg) translateX(20px)`
      }

      if (refName === 'black' && this.isPasswordCovering) {
        extra.transform = `skewX(${pos.skew}deg) translateX(10px)`
      }

      return extra
    },

    faceStyle (refName) {
      const pos = this.getCharacterPosition(refName)

      if (refName === 'purple') {
        return {
          left: `${45 + pos.faceX}px`,
          top: `${42 + pos.faceY}px`
        }
      }

      if (refName === 'black') {
        return {
          left: `${25 + pos.faceX}px`,
          top: `${30 + pos.faceY}px`
        }
      }

      if (refName === 'orange') {
        return {
          left: `${82 + pos.faceX}px`,
          top: `${88 + pos.faceY}px`
        }
      }

      return {
        left: `${50 + pos.faceX}px`,
        top: `${40 + pos.faceY}px`
      }
    },

    pupilStyle (refName, side) {
      if (this.isPasswordCovering) {
        return {
          transform: 'translate(0, 0)'
        }
      }

      if (this.isPasswordPeeking) {
        return {
          transform: side === 'left' ? 'translate(4px, 4px)' : 'translate(5px, 3px)'
        }
      }

      const center = this.getRefCenter(refName)
      const dx = this.mouseX - center.x
      const dy = this.mouseY - center.y
      const angle = Math.atan2(dy, dx)
      const distance = Math.min(Math.sqrt(dx * dx + dy * dy) / 28, 5)

      return {
        transform: `translate(${Math.cos(angle) * distance}px, ${Math.sin(angle) * distance}px)`
      }
    },

    limit (value, min, max) {
      return Math.max(min, Math.min(max, value))
    },

    switchMode () {
      this.mode = this.isLoginMode ? 'register' : 'login'
      this.errorText = ''
      this.focusField = ''

      this.$nextTick(() => {
        const refName = this.isLoginMode ? 'loginFormRef' : 'registerFormRef'
        if (this.$refs[refName]) {
          this.$refs[refName].clearValidate()
        }
      })
    },

    showForgetTip () {
      this.$msg.warning('当前演示版本未开放找回密码，请联系管理员重置密码。')
    },

    unwrapResponse (resp) {
      if (this.$unwrap) {
        return this.$unwrap(resp)
      }

      if (resp && resp.data && Object.prototype.hasOwnProperty.call(resp.data, 'data')) {
        return resp.data.data
      }

      return resp && resp.data ? resp.data : resp
    },

    pickErrorMessage (e) {
      if (!e) return ''

      if (e.response && e.response.data) {
        const data = e.response.data
        return data.message || data.msg || data.error || ''
      }

      return e.message || ''
    },

    async handleLogin () {
      this.errorText = ''

      this.$refs.loginFormRef.validate(async valid => {
        if (!valid) return

        this.loading = true

        try {
          const resp = await this.$http.post('/auth/login', {
            username: this.loginForm.username,
            password: this.loginForm.password
          })
          const data = this.unwrapResponse(resp) || {}
          const token = data.token || data.access_token || data.authorization || ''
          const user = data.user || data.current_user || data

          if (!token) {
            throw new Error('登录成功但后端未返回 token')
          }

          localStorage.setItem('token', token)
          localStorage.setItem('user', JSON.stringify(user || {}))

          if (this.rememberMe) {
            localStorage.setItem('remember_login', '1')
          } else {
            localStorage.removeItem('remember_login')
          }

          this.$msg.success('登录成功')
          const redirect = this.$route.query.redirect || '/home'
          this.$router.replace(redirect)
        } catch (e) {
          this.errorText = this.pickErrorMessage(e) || '登录失败，请检查用户名和密码'
          this.$msg.error(this.errorText)
        } finally {
          this.loading = false
        }
      })
    },

    async handleRegister () {
      this.errorText = ''

      this.$refs.registerFormRef.validate(async valid => {
        if (!valid) return

        this.loading = true

        try {
          await this.$http.post('/auth/register', {
            username: this.registerForm.username,
            password: this.registerForm.password,
            confirm_password: this.registerForm.confirm_password
          })

          this.$msg.success('注册成功，请使用新账号登录')
          this.loginForm.username = this.registerForm.username
          this.loginForm.password = ''
          this.registerForm = {
            username: '',
            password: '',
            confirm_password: ''
          }
          this.mode = 'login'
        } catch (e) {
          this.errorText = this.pickErrorMessage(e) || '注册失败，请检查用户名是否重复'
          this.$msg.error(this.errorText)
        } finally {
          this.loading = false
        }
      })
    }
  }
}
</script>

<style scoped>
.animated-login-page {
  min-height: 100vh;
  display: grid;
  grid-template-columns: minmax(520px, 1fr) minmax(520px, 0.92fr);
  background: #ffffff;
  overflow: hidden;
}

.login-visual-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 42px 52px;
  color: #ffffff;
  background:
    radial-gradient(circle at 58% 42%, rgba(255, 255, 255, 0.11), transparent 27%),
    radial-gradient(circle at 36% 70%, rgba(255, 255, 255, 0.08), transparent 32%),
    linear-gradient(135deg, #171717 0%, #262626 55%, #343434 100%);
  overflow: hidden;
}

.login-visual-panel::before {
  content: "";
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
  background-size: 24px 24px;
  opacity: 0.25;
}

.brand-block,
.visual-copy,
.character-stage,
.visual-footer {
  position: relative;
  z-index: 2;
}

.brand-block,
.mobile-brand {
  display: flex;
  align-items: center;
  gap: 13px;
}

.brand-mark {
  position: relative;
  width: 48px;
  height: 48px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.12);
  box-shadow:
    inset 0 0 0 1px rgba(255, 255, 255, 0.12),
    0 18px 45px rgba(0, 0, 0, 0.22);
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.brand-mark.light {
  background: #111111;
  box-shadow: 0 14px 28px rgba(17, 17, 17, 0.18);
}

.brand-mark-dot {
  position: absolute;
  width: 42px;
  height: 42px;
  left: 3px;
  top: 3px;
  border-radius: 14px;
  background: linear-gradient(135deg, #6c3ff5 0%, #65d7b2 100%);
  opacity: 0.92;
}

.brand-mark-text {
  position: relative;
  z-index: 2;
  color: #ffffff;
  font-size: 13px;
  font-weight: 900;
  letter-spacing: 1px;
}

.brand-mark-wave {
  position: absolute;
  z-index: 3;
  width: 28px;
  height: 9px;
  left: 10px;
  bottom: 9px;
  border-bottom: 2px solid rgba(255, 255, 255, 0.85);
  border-radius: 50%;
  transform: rotate(-6deg);
}

.brand-title {
  font-size: 23px;
  font-weight: 900;
  line-height: 1.15;
  color: #ffffff;
}

.brand-subtitle {
  margin-top: 5px;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.68);
}

.dark-title {
  color: #111111;
}

.dark-subtitle {
  color: #6b7280;
}

.visual-copy {
  max-width: 560px;
  margin-top: 40px;
}

.visual-copy h1 {
  margin: 0 0 14px;
  font-size: 34px;
  line-height: 1.25;
  font-weight: 900;
  letter-spacing: -0.6px;
}

.visual-copy p {
  margin: 0;
  color: rgba(255, 255, 255, 0.72);
  font-size: 15px;
  line-height: 1.8;
}

.character-stage {
  width: 600px;
  height: 430px;
  max-width: 100%;
  align-self: center;
  margin-top: 30px;
}

.character {
  position: absolute;
  bottom: 0;
  transform-origin: bottom center;
  transition: transform 0.55s ease, height 0.55s ease;
}

.purple-character {
  left: 95px;
  width: 188px;
  height: 380px;
  background: #6c3ff5;
  border-radius: 18px 18px 0 0;
  z-index: 1;
}

.black-character {
  left: 265px;
  width: 126px;
  height: 290px;
  background: #2d2d2d;
  border-radius: 14px 14px 0 0;
  z-index: 2;
}

.orange-character {
  left: 12px;
  width: 260px;
  height: 210px;
  background: #ff9b6b;
  border-radius: 140px 140px 0 0;
  z-index: 4;
}

.yellow-character {
  left: 380px;
  width: 158px;
  height: 245px;
  background: #ead84e;
  border-radius: 82px 82px 0 0;
  z-index: 5;
}

.face,
.dot-face {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 28px;
  transition: left 0.2s ease-out, top 0.2s ease-out;
}

.face-black {
  gap: 24px;
}

.eye-ball {
  width: 21px;
  height: 21px;
  border-radius: 50%;
  background: #ffffff;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.small-eye {
  width: 18px;
  height: 18px;
}

.eye-ball.blinking {
  height: 3px;
  transform: translateY(8px);
}

.eye-ball.blinking .pupil {
  display: none;
}

.pupil {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #2d2d2d;
  transition: transform 0.1s ease-out;
}

.small-pupil {
  width: 7px;
  height: 7px;
}

.dot-face {
  gap: 32px;
}

.dot-eye {
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: #2d2d2d;
  transition: transform 0.1s ease-out;
}

.mouth {
  position: absolute;
  left: -10px;
  top: 58px;
  width: 96px;
  height: 5px;
  border-radius: 999px;
  background: #2d2d2d;
}

/* 捂眼动画：本版改成更明显的“手掌覆盖眼睛”，并精准对齐黑色和橙色角色。 */
.cover-palm {
  position: absolute;
  opacity: 0;
  pointer-events: none;
  z-index: 80;
  border-radius: 999px;
  transition:
    opacity 0.25s ease,
    transform 0.38s ease,
    left 0.38s ease,
    top 0.38s ease;
}

.cover-palm::after {
  content: "";
  position: absolute;
  left: 8px;
  right: 8px;
  bottom: -7px;
  height: 9px;
  border-radius: 999px;
  opacity: 0.45;
}

/* 输入密码时，先把眼睛压暗，避免手掌边缘没有完全盖住时露出黑点。 */
.password-cover .eye-ball,
.password-cover .dot-eye {
  opacity: 0.08;
  transition: opacity 0.18s ease;
}

/* 紫色角色手掌：覆盖两个白眼位置。 */
.purple-palm-left,
.purple-palm-right {
  width: 54px;
  height: 34px;
  top: 36px;
  background: #4f2fd0;
  border: 2px solid rgba(255, 255, 255, 0.10);
  box-shadow:
    0 9px 18px rgba(0, 0, 0, 0.24),
    inset 0 2px 0 rgba(255, 255, 255, 0.12);
}

.purple-palm-left::after,
.purple-palm-right::after {
  background: #3d22a9;
}

.purple-palm-left {
  left: 30px;
  transform: translate(-44px, 30px) rotate(-35deg);
}

.purple-palm-right {
  left: 89px;
  transform: translate(44px, 30px) rotate(35deg);
}

.purple-character.password-cover .purple-palm-left {
  opacity: 1;
  left: 34px;
  top: 36px;
  transform: translate(0, 0) rotate(-8deg);
}

.purple-character.password-cover .purple-palm-right {
  opacity: 1;
  left: 86px;
  top: 36px;
  transform: translate(0, 0) rotate(8deg);
}

/* 黑色角色手掌：用偏灰色手掌 + 高光边缘，否则和身体混在一起看不见。 */
.black-palm-left,
.black-palm-right {
  width: 44px;
  height: 28px;
  top: 28px;
  background: #595959;
  border: 2px solid rgba(255, 255, 255, 0.16);
  box-shadow:
    0 8px 16px rgba(0, 0, 0, 0.36),
    inset 0 2px 0 rgba(255, 255, 255, 0.18);
}

.black-palm-left::after,
.black-palm-right::after {
  background: #252525;
}

.black-palm-left {
  left: 12px;
  transform: translate(-34px, 25px) rotate(-32deg);
}

.black-palm-right {
  left: 60px;
  transform: translate(34px, 25px) rotate(32deg);
}

.black-character.password-cover .black-palm-left {
  opacity: 1;
  left: 14px;
  top: 28px;
  transform: translate(0, 0) rotate(-7deg);
}

.black-character.password-cover .black-palm-right {
  opacity: 1;
  left: 57px;
  top: 28px;
  transform: translate(0, 0) rotate(7deg);
}

/* 橙色角色手掌：原版偏右，现在按两只眼睛中心重新对齐。 */
.orange-palm-left,
.orange-palm-right {
  width: 58px;
  height: 34px;
  top: 82px;
  background: #e9794f;
  border: 2px solid rgba(120, 55, 30, 0.20);
  box-shadow:
    0 8px 16px rgba(0, 0, 0, 0.22),
    inset 0 2px 0 rgba(255, 255, 255, 0.18);
}

.orange-palm-left::after,
.orange-palm-right::after {
  background: #d96840;
}

.orange-palm-left {
  left: 62px;
  transform: translate(-32px, 24px) rotate(-28deg);
}

.orange-palm-right {
  left: 108px;
  transform: translate(32px, 24px) rotate(28deg);
}

.orange-character.password-cover .orange-palm-left {
  opacity: 1;
  left: 58px;
  top: 82px;
  transform: translate(0, 0) rotate(-5deg);
}

.orange-character.password-cover .orange-palm-right {
  opacity: 1;
  left: 108px;
  top: 82px;
  transform: translate(0, 0) rotate(5deg);
}

/* 黄色角色手掌：保持原位置，但加大尺寸与阴影，保证视觉更清楚。 */
.yellow-palm-left,
.yellow-palm-right {
  width: 48px;
  height: 29px;
  top: 34px;
  background: #d7c743;
  border: 2px solid rgba(100, 90, 20, 0.18);
  box-shadow:
    0 7px 14px rgba(0, 0, 0, 0.20),
    inset 0 2px 0 rgba(255, 255, 255, 0.18);
}

.yellow-palm-left::after,
.yellow-palm-right::after {
  background: #c2b237;
}

.yellow-palm-left {
  left: 31px;
  transform: translate(-22px, 18px) rotate(-22deg);
}

.yellow-palm-right {
  left: 79px;
  transform: translate(22px, 18px) rotate(22deg);
}

.yellow-character.password-cover .yellow-palm-left {
  opacity: 1;
  left: 28px;
  top: 34px;
  transform: translate(0, 0) rotate(-5deg);
}

.yellow-character.password-cover .yellow-palm-right {
  opacity: 1;
  left: 78px;
  top: 34px;
  transform: translate(0, 0) rotate(5deg);
}

/* 显示密码时，不完全遮住，表现为“偷看”。 */
.peek-mode .cover-palm {
  opacity: 0.46;
  transform: translateY(18px) rotate(0deg) !important;
}

.visual-footer {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  color: rgba(255, 255, 255, 0.62);
  font-size: 13px;
}

.visual-footer span {
  padding: 8px 12px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.05);
}

.login-form-panel {
  min-height: 100vh;
  padding: 42px 58px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #ffffff;
}

.mobile-brand {
  display: none;
  margin-bottom: 24px;
}

.form-card {
  width: 100%;
  max-width: 430px;
}

.form-header {
  text-align: center;
  margin-bottom: 38px;
}

.form-header h2 {
  margin: 0 0 10px;
  font-size: 40px;
  line-height: 1.18;
  font-weight: 900;
  color: #000000;
  letter-spacing: -1px;
}

.form-header p {
  margin: 0;
  color: #5b6472;
  font-size: 16px;
  line-height: 1.7;
}

.form-alert {
  margin-bottom: 18px;
}

.password-eye {
  cursor: pointer;
  color: #777777;
  line-height: 40px;
  font-size: 18px;
}

.form-options {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin: -2px 0 22px;
}

.soft-link {
  color: #111111;
  cursor: pointer;
  font-size: 15px;
}

.soft-link:hover {
  text-decoration: underline;
}

.main-button {
  width: 100%;
  height: 58px;
  border-radius: 10px;
  border: none;
  background: #171717;
  color: #ffffff;
  font-size: 17px;
  font-weight: 800;
  letter-spacing: 0.5px;
}

.main-button:hover,
.main-button:focus {
  background: #000000;
  color: #ffffff;
}

.mode-switch {
  margin-top: 28px;
  text-align: center;
  color: #6b7280;
  font-size: 15px;
}

.switch-button {
  border: none;
  background: transparent;
  color: #111111;
  font-size: 15px;
  font-weight: 800;
  cursor: pointer;
  padding: 0 0 0 6px;
}

.switch-button:hover {
  text-decoration: underline;
}

.project-note {
  margin-top: 22px;
  padding: 13px 14px;
  border-radius: 12px;
  background: #f7f7f7;
  color: #707070;
  font-size: 13px;
  line-height: 1.65;
}

.animated-login-page /deep/ .el-input__inner {
  height: 60px;
  line-height: 60px;
  border-radius: 10px;
  border-color: #e5e7eb;
  color: #111111;
  font-size: 16px;
  padding-left: 16px;
  background: #ffffff;
}

.animated-login-page /deep/ .el-input__inner:focus {
  border-color: #111111;
}

.animated-login-page /deep/ .el-form-item {
  margin-bottom: 24px;
}

.animated-login-page /deep/ .el-form-item__label {
  padding-bottom: 8px;
  color: #000000;
  font-size: 16px;
  font-weight: 500;
}

.animated-login-page /deep/ .el-checkbox__label {
  color: #111111;
  font-size: 15px;
}

.animated-login-page /deep/ .el-checkbox__input.is-checked .el-checkbox__inner {
  background-color: #111111;
  border-color: #111111;
}

.animated-login-page /deep/ .el-checkbox__input.is-checked + .el-checkbox__label {
  color: #111111;
}

@media (max-width: 1080px) {
  .animated-login-page {
    grid-template-columns: 1fr;
  }

  .login-visual-panel {
    display: none;
  }

  .login-form-panel {
    padding: 30px 22px;
  }

  .mobile-brand {
    display: flex;
  }

  .form-header h2 {
    font-size: 32px;
  }
}
</style>
